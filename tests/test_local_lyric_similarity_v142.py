import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klone.local_lyric_similarity import compare_lyrics


class LocalLyricSimilarityV142(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.a=self.root/"first.txt"
        self.b=self.root/"second.txt"

    def compare(self,a,b):
        self.a.write_bytes(a.encode("utf-8"))
        self.b.write_bytes(b.encode("utf-8"))
        return compare_lyrics(self.a,self.b)

    def test_identity(self):
        r=self.compare("Kylmä kivi\n","Kylmä kivi\n")
        self.assertTrue(r["same_source_bytes"])
        self.assertEqual(r["relation"],"identical_source_bytes")
        self.assertEqual(r["overlap"]["words"]["multiset_jaccard"],1)

    def test_normalization(self):
        r=self.compare("[Verse 1]\nKYLMÄ kivi!\n","\ufeff[Chorus]\nkylma\u0308 KIVI.\r\n")
        self.assertFalse(r["same_source_bytes"])
        self.assertEqual(r["relation"],"identical_normalized_lines")
        self.assertEqual(r["line_order"]["shared_in_order_count"],1)

    def test_relineation(self):
        r=self.compare("kylmä kivi\nkaiku kantaa","kylmä kivi kaiku kantaa")
        self.assertEqual(r["relation"],"identical_normalized_word_sequence")
        self.assertEqual(r["overlap"]["within_line_trigrams"]["shared_count"],0)
        self.assertEqual(r["line_order"]["shared_in_order_count"],0)

    def test_reordered(self):
        r=self.compare("kylmä kivi\nkaiku kantaa\nkylmä kivi",
                       "kylmä kivi\nkylmä kivi\nkaiku kantaa")
        self.assertEqual(r["relation"],"same_normalized_lines_reordered")
        self.assertEqual(r["overlap"]["normalized_lines"]["multiset_jaccard"],1)
        self.assertEqual(r["line_order"]["shared_in_order_count"],2)

    def test_directional_multiplicity(self):
        r=self.compare("kylmä kivi\nkylmä kivi","kylmä kivi\ntuuli")
        m=r["overlap"]["normalized_lines"]
        self.assertEqual(r["relation"],"shared_normalized_lines")
        self.assertEqual(m["shared_count"],1)
        self.assertEqual(m["union_count"],3)
        self.assertEqual(m["first_coverage"],.5)
        self.assertEqual(m["second_coverage"],.5)
        r=self.compare("kylmä kivi","kylmä kivi\ntuuli\nmeri")
        m=r["overlap"]["normalized_lines"]
        self.assertEqual(m["first_coverage"],1)
        self.assertAlmostEqual(m["second_coverage"],1/3)

    def test_shared_phrase(self):
        r=self.compare("kylmä kivi kaiku kantaa","yöllä kylmä kivi kaiku soi")
        self.assertEqual(r["relation"],"shared_within_line_trigrams")
        m=r["overlap"]["within_line_trigrams"]
        self.assertEqual((m["first_count"],m["second_count"],m["shared_count"]),(2,3,1))
        self.assertEqual(m["multiset_jaccard"],.25)

    def test_word_overlap_not_line_overlap(self):
        r=self.compare("kylmä kivi kaiku","kaiku kivi kylmä")
        self.assertEqual(r["overlap"]["words"]["multiset_jaccard"],1)
        self.assertEqual(r["relation"],"no_shared_lines_or_trigrams")

    def test_empty(self):
        r=self.compare("[Verse]","[Chorus]")
        self.assertEqual(r["relation"],"insufficient_lyric_content")
        self.assertIsNone(r["overlap"]["words"]["multiset_jaccard"])
        self.assertIsNone(r["line_order"]["first_coverage"])
        r=self.compare("","kivi")
        self.assertIsNone(r["overlap"]["words"]["first_coverage"])
        self.assertEqual(r["overlap"]["words"]["second_coverage"],0)

    def test_lcs_limit(self):
        with patch("klone.local_lyric_similarity.MAX_LCS_CELLS",3):
            r=self.compare("kivi\nmeri","meri\nkivi")
        self.assertEqual(r["line_order"]["status"],"cell_limit")
        self.assertIsNone(r["line_order"]["shared_in_order_count"])
        self.assertEqual(r["overlap"]["normalized_lines"]["shared_count"],2)

    def test_input_limit(self):
        with patch("klone.local_lyric_similarity.MAX_TOKENS",2):
            with self.assertRaises(ValueError):
                self.compare("kivi meri tuuli","kivi")

    def test_cli_privacy_replay(self):
        r=self.compare("yksityinensana kivi","yksityinensana meri")
        args=[sys.executable,"-m","klone.local_lyric_similarity",str(self.a),str(self.b)]
        a=subprocess.check_output(args)
        b=subprocess.check_output(args)
        self.assertEqual(a,b)
        self.assertEqual(json.loads(a),r)
        self.assertNotIn(b"yksityinensana",a)
        self.assertNotIn(str(self.root).encode(),a)
        self.b.unlink()
        bad=subprocess.run(args,capture_output=True)
        self.assertEqual(bad.returncode,2)
        self.assertEqual(bad.stdout,b"")
