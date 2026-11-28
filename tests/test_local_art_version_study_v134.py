"""Controlled tests for the offline artwork version study."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image
from klone.local_art_version_study import version_study, main
from klone.local_art_comparison import compare_artworks
from klone.local_creative_archive import creative_archive
from klone.finnish_rhyme_network import rhyme_network


class LocalArtVersionStudyV134(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = self.root / "private_a.txt"
        self.b = self.root / "private_b.txt"
        self.c = self.root / "private_c.txt"
        self.a.write_text("kantaa\n", encoding="utf-8")
        self.b.write_text("kantaa rantaa\n", encoding="utf-8")
        self.c.write_text("vaa'an soi\n", encoding="utf-8")

    def test_explicit_order_and_repeated_versions(self):
        r = version_study("lyrics", [self.b,self.a,self.a,self.b])
        self.assertEqual([v["first_occurrence_version"] for v in r["versions"]], [1,2,2,1])
        self.assertEqual(r["inventory"], {
            "version_count":4, "unique_source_count":2, "repeated_source_count":2,
            "adjacent_transition_count":3, "unchanged_adjacent_count":1,
        })
        self.assertTrue(r["first_to_last"]["comparison"]["same_source_bytes"])
        self.assertFalse(r["adjacent_transitions"][0]["comparison"]["same_source_bytes"])

    def test_base_comparison_compatibility(self):
        r = version_study("lyrics", [self.a,self.b,self.c])
        self.assertEqual(r["adjacent_transitions"][0]["comparison"],
                         compare_artworks("lyrics",self.a,self.b))
        self.assertEqual(r["first_to_last"]["comparison"],
                         compare_artworks("lyrics",self.a,self.c))

    def test_advanced_lyric_deltas(self):
        r = version_study("lyrics",[self.a,self.b])
        t = r["adjacent_transitions"][0]
        metrics = {m["metric"]:m for m in t["advanced_lyric_metrics"]}
        self.assertEqual(metrics["rhyme_candidate_edges"]["delta_second_minus_first"],1)
        self.assertEqual(metrics["rhyme_connected_occurrence_fraction"]["delta_second_minus_first"],1)
        self.assertEqual(metrics["whole_text_primary_syllables"]["delta_second_minus_first"],2)
        self.assertEqual(r["first_to_last"],t)

    def test_incomplete_and_empty(self):
        r = version_study("lyrics",[self.a,self.c])
        m = {m["metric"]:m for m in r["first_to_last"]["advanced_lyric_metrics"]}
        self.assertEqual(m["whole_text_primary_syllables"]["status"],"undefined")
        self.assertIsNone(m["whole_text_primary_syllables"]["delta_second_minus_first"])
        self.c.write_text("",encoding="utf-8")
        r = version_study("lyrics",[self.a,self.c])
        m = {m["metric"]:m for m in r["first_to_last"]["advanced_lyric_metrics"]}
        self.assertIsNone(m["rhyme_connected_occurrence_fraction"]["second"])
        self.assertEqual(m["whole_text_primary_syllables"]["second"],0)

    def test_advanced_once_per_source(self):
        with patch("klone.local_art_version_study.rhyme_network",wraps=rhyme_network) as analyze:
            version_study("lyrics",[self.a,self.b,self.a])
            self.assertEqual(analyze.call_count,2)

    def test_source_change_aborts(self):
        def capture(items):
            r = creative_archive(items)
            self.a.write_text("new content",encoding="utf-8")
            return r
        with patch("klone.local_art_version_study.creative_archive",side_effect=capture):
            with self.assertRaisesRegex(ValueError,"changed during analysis"):
                version_study("lyrics",[self.a,self.b])

    def test_image_context_mismatch(self):
        a,b = self.root/"a.png",self.root/"b.png"
        Image.new("RGB",(4,4),"black").save(a)
        Image.new("RGB",(8,4),"white").save(b)
        r = version_study("image",[a,b])
        self.assertEqual(r["first_to_last"]["base_status_counts"],{"context_mismatch":7})
        self.assertEqual(r["first_to_last"]["advanced_lyric_metrics"],[])
        self.assertIsNone(r["versions"][0]["lyric_details"])

    def test_audio_duration_comparable(self):
        paths = [self.root/"a.wav",self.root/"b.wav"]
        for path, frames in zip(paths,(800,1600)):
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(8000)
                f.writeframes(b"\0\0"*frames)
        r = version_study("audio",paths)
        m = {m["metric"]:m for m in r["first_to_last"]["comparison"]["metrics"]}
        self.assertAlmostEqual(m["duration_seconds"]["delta_second_minus_first"],.1)
        self.assertEqual(m["channel_1.rms"]["status"],"context_mismatch")

    def test_limits(self):
        for paths in ([],[self.a],[self.a]*13):
            with self.assertRaises(ValueError):
                version_study("lyrics",paths)
        with self.assertRaises(ValueError):
            version_study("unknown",[self.a,self.b])

    def test_cli_privacy_replay(self):
        before = self.a.read_bytes(), self.b.read_bytes()
        r = version_study("lyrics",[self.a,self.b])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["lyrics",str(self.a),str(self.b)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        self.assertEqual(r,version_study("lyrics",[self.a,self.b]))
        self.assertNotIn("kantaa",out.getvalue())
        self.assertNotIn(str(self.root),out.getvalue())
        self.assertEqual((self.a.read_bytes(),self.b.read_bytes()),before)

    def test_cli_no_partial(self):
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main(["lyrics",str(self.a),str(self.root/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
