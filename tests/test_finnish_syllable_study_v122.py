"""Analytic fixtures for written Finnish syllable candidates."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from klone.finnish_syllable_study import analyze_syllables, syllabify_word, main


class FinnishSyllableStudyV122(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "private_lyrics.txt"

    def analyze(self, text):
        self.path.write_bytes(text.encode("utf-8"))
        return analyze_syllables(self.path)

    def test_consonant_boundaries(self):
        for word, expected in (
            ("kala",["ka","la"]),("kissa",["kis","sa"]),
            ("myrskyihin",["myrs","kyi","hin"]),("kengät",["ken","gät"]),
            ("omena",["o","me","na"]),("katu",["ka","tu"]),
        ):
            with self.subTest(word=word):
                self.assertEqual(syllabify_word(word)["candidate"],expected)

    def test_long_vowels(self):
        for word, expected in (
            ("saapuu",["saa","puu"]),("ääni",["ää","ni"]),
            ("tuulee",["tuu","lee"]),("taloon",["ta","loon"]),
        ):
            with self.subTest(word=word):
                self.assertEqual(syllabify_word(word)["candidate"],expected)

    def test_initial_diphthongs(self):
        for word, expected in (
            ("pieni",["pie","ni"]),("tuoli",["tuo","li"]),
            ("yö",["yö"]),("koulu",["kou","lu"]),("laiva",["lai","va"]),
        ):
            with self.subTest(word=word):
                r = syllabify_word(word)
                self.assertEqual(r["candidate"],expected)
                self.assertIn("diphthong_morphology_unchecked",r["flags"])

    def test_hiatus(self):
        for word, expected in (
            ("radio",["ra","di","o"]),("sanoa",["sa","no","a"]),
            ("korkea",["kor","ke","a"]),("paperien",["pa","pe","ri","en"]),
        ):
            with self.subTest(word=word):
                self.assertEqual(syllabify_word(word)["candidate"],expected)
        self.assertIn("later_opening_diphthong_or_compound_possible",
                      syllabify_word("paperien")["flags"])

    def test_later_uy_alternative(self):
        r = syllabify_word("rakkautta")
        self.assertEqual(r["candidate"],["rak","kaut","ta"])
        self.assertEqual(r["alternate"],["rak","ka","ut","ta"])
        self.assertIn("later_u_y_boundary_variable",r["flags"])
        self.assertIsNone(syllabify_word("koulu")["alternate"])

    def test_three_vowels_and_normalization(self):
        r = syllabify_word("PÄÄASIA")
        self.assertEqual(r["candidate"],["pää","a","si","a"])
        self.assertIn("three_or_more_adjacent_vowels",r["flags"])
        self.assertEqual(syllabify_word("YO\u0308"),syllabify_word("yö"))

    def test_unsupported_words(self):
        for word in ("","123","rock’n","vaa'an","sana-sana","åbo","é"):
            with self.subTest(word=word):
                self.assertIsNone(syllabify_word(word)["candidate"])
        self.assertEqual(syllabify_word("zzz")["flags"],["no_recognized_vowel"])

    def test_sections_and_aggregate(self):
        r = self.analyze("[Verse 1]\nRadio soi\nRakkautta\n\n[Chorus]\nYö saapuu\n")
        s = r["summary"]
        self.assertEqual(s["lyric_line_count"],3)
        self.assertEqual(s["word_token_count"],5)
        self.assertEqual(s["candidate_syllables_in_estimated_words"],10)
        self.assertEqual(s["alternate_syllables_in_estimated_words"],11)
        self.assertEqual([x["source_line"] for x in r["line_metrics"]],[2,3,6])

    def test_partial_and_empty(self):
        r = self.analyze("Yö rock’n\nzzz")
        self.assertEqual(r["summary"]["unestimated_word_count"],2)
        self.assertEqual(r["line_metrics"][0]["candidate_syllables_in_estimated_words"],1)
        self.assertIsNone(r["line_metrics"][0]["complete_line_candidate_count"])
        self.assertIsNone(r["line_metrics"][1]["complete_line_candidate_count"])
        self.assertEqual(self.analyze("")["summary"]["word_token_count"],0)

    def test_limits_and_encoding(self):
        with patch("klone.finnish_syllable_study.MAX_BYTES",2), self.assertRaises(ValueError):
            self.analyze("sana")
        with patch("klone.finnish_syllable_study.MAX_LINES",1), self.assertRaises(ValueError):
            self.analyze("yö\npäivä")
        with patch("klone.finnish_syllable_study.MAX_LINE_CHARS",2), self.assertRaises(ValueError):
            self.analyze("sana")
        self.path.write_bytes(b"\xff")
        with self.assertRaises(UnicodeDecodeError):
            analyze_syllables(self.path)

    def test_fingerprint_privacy_replay(self):
        r = self.analyze("Uniikkisana kaikuu")
        self.assertEqual(r["source"]["sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(r,analyze_syllables(self.path))
        payload = json.dumps(r).lower()
        self.assertNotIn("uniikkisana",payload)
        self.assertNotIn("private_lyrics",payload)
        self.assertEqual(len(r["rule_sources"]),3)

    def test_cli(self):
        r = self.analyze("Radio soi")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main([str(self.path.parent/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
