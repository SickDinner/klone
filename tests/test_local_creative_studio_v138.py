from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image
from klone.local_creative_studio import build_studio, render_studio, main
from klone.finnish_lyric_corpus import corpus_study
from klone.lyric_music_rhythm_study import rhythm_study
from klone.local_art_version_study import version_study
from klone.art_lightness_observation import lightness_study
from klone.local_art_multivariate_study import multivariate_study


class LocalCreativeStudioV138(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.root = root
        self.a = root/"a.txt"
        self.b = root/"b.txt"
        self.c = root/"c.txt"
        for p,t in ((self.a,"kantaa rantaa"),(self.b,"kantaa rantaa\nRadio soi"),
                    (self.c,"Kivi\nHiljaisuus ja humina\nMaa saa")):
            p.write_text(t,encoding="utf-8")
        self.dark = root/"dark.png"
        self.light = root/"light.png"
        Image.new("RGB",(8,8),(0,0,0)).save(self.dark)
        Image.new("RGB",(8,8),(255,255,255)).save(self.light)
        self.audio = root/"silent.wav"
        with wave.open(str(self.audio),"wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\0"*16000)
        self.items = [("lyrics",self.a),("lyrics",self.b),("lyrics",self.c),
                      ("image",self.dark),("image",self.light),("audio",self.audio)]
        self.options = dict(versions=[[1,2,1]],rhythms=[(2,6,4)],
                            trials=[(4,5,"second"),(5,4,"missing")],
                            tolerance=1,observation_kind="synthetic")

    def test_complete_studio(self):
        r = build_studio(self.items,**self.options)
        self.assertEqual(r["schema"],"klone.local_creative_studio.v1")
        self.assertEqual(r["lab"]["archive"]["inventory"]["unique_record_count"],6)
        self.assertEqual(r["lyric_corpus"]["inventory"]["unique_record_count"],3)
        self.assertEqual(r["version_studies"][0]["report"]["inventory"]["version_count"],3)
        self.assertIsNone(r["rhythm_scenarios"][0]["report"]["scenario"]["pulse_rate_candidate_bpm"])
        self.assertEqual(r["lightness_observations"]["summary"]["agreement_count"],1)

    def test_standalone_equivalence(self):
        r = build_studio(self.items,**self.options)
        self.assertEqual(r["lyric_corpus"],corpus_study([self.a,self.b,self.c]))
        self.assertEqual(r["version_studies"][0]["report"],version_study("lyrics",[self.a,self.b,self.a]))
        self.assertEqual(r["rhythm_scenarios"][0]["report"],rhythm_study(self.b,self.audio,pulses_per_line=4))
        self.assertEqual(r["lightness_observations"],lightness_study(
            [(self.dark,self.light,"second"),(self.light,self.dark,"missing")],
            tolerance=1,observation_kind="synthetic"))
        m = multivariate_study(self.items)
        self.assertEqual(r["multivariate_profiles"]["groups"],m["groups"])
        self.assertEqual(r["multivariate_profiles"]["source_statistics_sha256"],m["source_statistics_sha256"])

    def test_optional_studies_absent(self):
        r = build_studio([("image",self.dark)])
        self.assertIsNone(r["lyric_corpus"])
        self.assertIsNone(r["lightness_observations"])
        self.assertEqual(r["version_studies"],[])
        self.assertEqual(r["rhythm_scenarios"],[])
        self.assertIn("Not selected.",render_studio(r))

    def test_invalid_indices_before_analysis(self):
        for opts in (dict(versions=[[1,7]]),dict(versions=[[1,4]]),
                     dict(rhythms=[(4,6,4)]),dict(rhythms=[(1,6,0)]),
                     dict(trials=[(4,5,"second")]),dict(tolerance=1),
                     dict(versions=[[1,2]]*4)):
            with self.subTest(opts=opts),patch("klone.local_creative_studio.build_study") as base:
                with self.assertRaises(ValueError):
                    build_studio(self.items,**opts)
                base.assert_not_called()

    def test_changed_corpus_rejected(self):
        def altered(paths):
            self.a.write_text("changed",encoding="utf-8")
            return corpus_study(paths)
        with patch("klone.local_creative_studio.corpus_study",side_effect=altered):
            with self.assertRaisesRegex(ValueError,"corpus selection changed"):
                build_studio(self.items)

    def test_changed_derived_rejected(self):
        def altered(paths):
            r = corpus_study(paths)
            r["observations"][0]["advanced_sources"][0]["report_sha256"] = "0"*64
            return r
        with patch("klone.local_creative_studio.corpus_study",side_effect=altered):
            with self.assertRaisesRegex(ValueError,"derived report changed"):
                build_studio(self.items)

    def test_changed_rhythm_source_rejected(self):
        def altered(a,b,*,pulses_per_line):
            r = rhythm_study(a,b,pulses_per_line=pulses_per_line)
            r["sources"]["audio"]["sha256"] = "0"*64
            return r
        with patch("klone.local_creative_studio.rhythm_study",side_effect=altered):
            with self.assertRaisesRegex(ValueError,"rhythm source changed"):
                build_studio(self.items,rhythms=[(1,6,4)])

    def test_render_replay_privacy(self):
        a = render_studio(build_studio(self.items,**self.options))
        b = render_studio(build_studio(self.items,**self.options))
        self.assertEqual(a,b)
        self.assertIn("KLONE V13.8 | Creative Studio",a)
        self.assertIn('href="#studio"',a)
        self.assertIn("Content-Security-Policy",a)
        self.assertNotIn("<script",a.lower())
        self.assertNotIn(str(self.root),a)
        self.assertNotIn("kantaa rantaa",a)
        self.assertIn("Complete observation report",a)

    def test_cli_no_partial_on_error(self):
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as err:
            main(["--item","lyrics",str(self.a),"--version","1","2"])
        self.assertEqual(err.exception.code,2)
        self.assertEqual(out.getvalue(),"")

    def test_cli_validation_failure_visible(self):
        from klone.extended_creative_lab import build_study
        r = build_study([("image",self.dark)])
        r["reference_validation"]["status_counts"] = {"failed":1}
        with patch("klone.local_creative_studio.build_study",return_value=r):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["--item","image",str(self.dark)]),1)
        self.assertIn("failed",out.getvalue())
