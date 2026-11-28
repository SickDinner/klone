"""Analytic fixtures for written Finnish poetry-pattern research."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from klone.finnish_poetry_patterns import analyze_poetry, main


class FinnishPoetryPatternsV123(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private_poem.txt"

    def analyze(self,text):
        self.path.write_bytes(text.encode("utf-8"))
        return analyze_poetry(self.path)

    def test_longest_nucleus_suffix(self):
        for text, label in (
            ("maa\nsaa","one_nucleus"),
            ("kantaa\nrantaa","two_nuclei"),
            ("kaikuva\nvaikuva","three_or_more_nuclei"),
            ("kala\nkela","no_match"),
        ):
            with self.subTest(text=text):
                r = self.analyze(text)["line_end_pairs"]
                self.assertEqual(r["pair_count"],1)
                self.assertEqual(r["counts"][label],1)
                self.assertEqual(sum(r["counts"].values()),1)

    def test_internal_identity_separated(self):
        r = self.analyze("Maa saa MAA")
        p = r["within_line_pairs"]
        self.assertEqual(p["pair_count"],3)
        self.assertEqual(p["counts"]["identical_word"],1)
        self.assertEqual(p["counts"]["one_nucleus"],2)
        self.assertEqual(p["distinct_word_candidates"],2)
        self.assertEqual(r["line_end_pairs"]["pair_count"],0)
        self.assertEqual(r["candidate_examples"][0]["positions"],[[1,1],[1,2]])

    def test_end_distance_and_stanza_boundaries(self):
        r = self.analyze("maa\nkissa\npala\nsaa\nkaikuva\n\n[Chorus]\nmaa\nsaa")
        self.assertEqual(r["structure"]["stanzas"],2)
        self.assertEqual(r["line_end_pairs"]["pair_count"],10)
        self.assertEqual(r["line_end_pairs"]["counts"]["one_nucleus"],2)
        examples = [e for e in r["candidate_examples"] if e["scope"]=="line_end"]
        self.assertEqual([e["positions"] for e in examples],
                         [[[1,1],[4,1]],[[8,1],[9,1]]])

    def test_consonant_onsets(self):
        r = self.analyze("Kylmä kivi kivi kala\nYö uusi")
        self.assertEqual(r["adjacent_consonant_onsets"],
                         {"eligible_pairs":3,"distinct_word_matches":2,"fraction":2/3})

    def test_syllable_distribution_and_alternate(self):
        r = self.analyze("[Verse]\nRadio soi\nRakkautta\nYö saapuu")
        s = r["structure"]
        self.assertEqual(s["primary_syllable_count_distribution"],
                         [{"syllables":3,"lines":2},{"syllables":4,"lines":1}])
        self.assertEqual([x["source_line"] for x in s["line_metrics"]],[2,3,4])
        self.assertEqual(s["line_metrics"][1]["alternate_syllable_count"],4)

    def test_unestimated_not_zero(self):
        r = self.analyze("Yö zzz\nzzz")
        self.assertEqual(r["structure"]["incomplete_line_count"],2)
        self.assertEqual(r["structure"]["primary_syllable_count_distribution"],[])
        self.assertIsNone(r["structure"]["line_metrics"][0]["primary_syllable_count"])
        self.assertEqual(r["within_line_pairs"]["counts"]["unestimated"],1)
        self.assertEqual(r["line_end_pairs"]["counts"]["unestimated"],1)
        self.assertIsNone(r["adjacent_consonant_onsets"]["fraction"])

    def test_examples_bounded_not_counts(self):
        with patch("klone.finnish_poetry_patterns.MAX_EXAMPLES",1):
            r = self.analyze("maa saa taa")
        self.assertEqual(r["within_line_pairs"]["distinct_word_candidates"],3)
        self.assertEqual(len(r["candidate_examples"]),1)
        self.assertTrue(r["candidate_examples_truncated"])

    def test_limits(self):
        for field,value,content in (
            ("MAX_BYTES",2,"sana"),("MAX_LINES",1,"yö\npäivä"),
            ("MAX_LINE_CHARS",2,"sana"),("MAX_TOKENS",1,"yö\npäivä"),
            ("MAX_LINE_TOKENS",1,"yö päivä"),
        ):
            with self.subTest(field=field):
                with patch("klone.finnish_poetry_patterns."+field,value), self.assertRaises(ValueError):
                    self.analyze(content)
        self.path.write_bytes(b"\xff")
        with self.assertRaises(UnicodeDecodeError):
            analyze_poetry(self.path)

    def test_empty(self):
        r = self.analyze("[Intro]\n\n")
        self.assertEqual(r["structure"]["lyric_lines"],0)
        self.assertEqual(r["structure"]["stanzas"],0)
        self.assertEqual(r["line_end_pairs"]["pair_count"],0)
        self.assertIsNone(r["adjacent_consonant_onsets"]["fraction"])
        self.assertFalse(r["candidate_examples_truncated"])

    def test_fingerprint_normalization_replay(self):
        r = self.analyze("Uniikkisana kaikuu\nYO\u0308\nyö")
        self.assertEqual(r["source"]["sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(r,analyze_poetry(self.path))
        self.assertEqual(r["line_end_pairs"]["counts"]["identical_word"],1)
        payload = json.dumps(r).lower()
        self.assertNotIn("uniikkisana",payload)
        self.assertNotIn("private_poem",payload)

    def test_cli(self):
        r = self.analyze("maa saa")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.path.parent/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
