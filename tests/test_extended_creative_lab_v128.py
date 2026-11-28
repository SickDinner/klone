"""Integration tests for V12.8 local advanced artwork reports."""
from contextlib import redirect_stdout, redirect_stderr
from html import unescape
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image
from klone.extended_creative_lab import build_study, render_study, main
from klone.local_art_collection_statistics import collection_statistics
from klone.local_creative_archive import _digest


class ExtendedCreativeLabV128(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = self.root/"private_art.png"
        self.audio = self.root/"private_music.wav"
        self.lyrics = self.root/"private_lyrics.txt"
        Image.new("RGB",(4,4),(128,128,128)).save(self.image)
        with wave.open(str(self.audio),"wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(8000)
            f.writeframes(b"\0\0"*800)
        self.lyrics.write_text("[Verse]\nUniikkisana soi\nValo voi\n",encoding="utf-8")
        self.items = [("image",self.image),("audio",self.audio),("lyrics",self.lyrics)]

    def test_inventory_and_fingerprints(self):
        r = build_study(self.items+[self.items[-1]])
        self.assertEqual(r["archive"]["inventory"]["unique_record_count"],3)
        self.assertEqual(r["archive"]["inventory"]["duplicate_selection_count"],1)
        self.assertEqual(len(r["advanced_reports"]),4)
        records = {x["record_id"]:x for x in r["archive"]["records"]}
        for a in r["advanced_reports"]:
            self.assertEqual(a["report"]["source"]["sha256"],records[a["record_id"]]["source_sha256"])
            self.assertEqual(a["report_sha256"],_digest(a["report"]))

    def test_statistics_match_standalone(self):
        self.assertEqual(build_study(self.items)["statistics"],collection_statistics(self.items))

    def test_comparison_reuses_base_records(self):
        r = build_study(self.items,[("lyrics",self.lyrics,self.lyrics)])
        self.assertTrue(r["comparisons"][0]["same_source_bytes"])
        self.assertEqual(r["comparisons"][0]["first_record"]["record_id"],
                         r["archive"]["records"][-1]["record_id"])

    def test_reject_unselected_comparison(self):
        with patch("klone.extended_creative_lab.creative_archive") as a:
            with self.assertRaisesRegex(ValueError,"endpoints"):
                build_study(self.items,[("lyrics",self.lyrics,self.root/"unselected.txt")])
            a.assert_not_called()

    def test_changed_source_aborts(self):
        from klone.finnish_syllable_study import analyze_syllables
        def changed(path):
            path.write_text("Muuttunut",encoding="utf-8")
            return analyze_syllables(path)
        with patch("klone.extended_creative_lab.analyze_syllables",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"source changed"):
                build_study(self.items)

    def test_duplicate_advanced_analyzed_once(self):
        from klone.finnish_syllable_study import analyze_syllables
        with patch("klone.extended_creative_lab.analyze_syllables",wraps=analyze_syllables) as a:
            build_study([self.items[-1]]*2)
            self.assertEqual(a.call_count,1)

    def test_document_and_payloads(self):
        r = build_study(self.items)
        doc = render_study(r)
        for key in ("inventory","artworks","comparisons","statistics","validation","scope"):
            self.assertIn('href="#'+key+'"',doc)
            self.assertIn('id="'+key+'"',doc)
        self.assertIn("Content-Security-Policy",doc)
        self.assertNotIn("<script",doc)
        self.assertNotIn("<img",doc)
        payloads = [json.loads(unescape(x)) for x in re.findall(r"<pre>(.*?)</pre>",doc,re.S)]
        for a in r["advanced_reports"]:
            self.assertIn(a,payloads)
        self.assertIn(r["statistics"],payloads)
        self.assertIn(r["synthetic_validation"],payloads)
        self.assertIn(r["reference_validation"],payloads)
        self.assertIn(r["archive"],payloads)

    def test_replay_privacy_no_mutation(self):
        before = {p:hashlib.sha256(p.read_bytes()).hexdigest() for _,p in self.items}
        doc = render_study(build_study(self.items))
        self.assertEqual(doc,render_study(build_study(self.items)))
        self.assertNotIn(str(self.root),doc)
        self.assertNotIn("Uniikkisana",doc)
        self.assertNotIn("private_art.png",doc)
        self.assertEqual(before,{p:hashlib.sha256(p.read_bytes()).hexdigest() for _,p in self.items})

    def test_validation_failure_visible_and_exit(self):
        from klone.art_reference_validation import reference_validation
        r = reference_validation()
        r["checks"][0]["status"] = "failed"
        r["status_counts"] = {"failed":1,"passed":10}
        out = io.StringIO()
        with patch("klone.extended_creative_lab.reference_validation",return_value=r):
            with redirect_stdout(out):
                self.assertEqual(main(["--item","lyrics",str(self.lyrics)]),1)
        self.assertIn("failed",out.getvalue())
        self.assertIn("nist_numacc1_mean",out.getvalue())

    def test_cli_failure_no_partial_html(self):
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main(["--item","lyrics",str(self.root/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
