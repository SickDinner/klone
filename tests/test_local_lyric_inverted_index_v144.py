import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klone.local_lyric_inverted_index import build_index, _capture
from klone.local_lyric_similarity_matrix import similarity_matrix


class LocalLyricInvertedIndexV144(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def make(self,name,content):
        p=self.root/name
        p.write_text(content,encoding="utf-8")
        return p

    def test_dense_equivalence(self):
        paths=[self.make(str(i),s) for i,s in enumerate((
            "kivi meri\ntuuli yö","KIVI MERI!\ntuuli yö",
            "tuuli yö\nkivi meri","kivi meri tuuli yö",
            "kivi meri\npimeä yö","kivi meri tuuli päivä",
            "aurinko nousee","[Verse]","[Chorus]","kivi meri\ntuuli yö"))]
        dense=similarity_matrix(paths)
        sparse=build_index(paths)
        excluded={"insufficient_lyric_content","no_shared_lines_or_trigrams"}
        expected={tuple(p["record_ids"]):p["report"] for p in dense["pairs"]
                  if p["report"]["relation"] not in excluded}
        self.assertEqual(len(sparse["candidate_pairs"]),len(expected))
        for p in sparse["candidate_pairs"]:
            r=expected[tuple(p["record_ids"])]
            for k in ("relation","overlap","line_order"):
                self.assertEqual(p[k],r[k])
        inv=sparse["inventory"]
        self.assertEqual(inv["noncandidate_nonempty_pair_count"],
                         dense["inventory"]["relation_counts"]["no_shared_lines_or_trigrams"])
        self.assertEqual(inv["insufficient_content_pair_count"],
                         dense["inventory"]["relation_counts"]["insufficient_lyric_content"])
        self.assertEqual(inv["possible_pair_count"],dense["inventory"]["pair_count"])

    def test_relineation_without_shared_trigram(self):
        a=self.make("a","kivi\nmeri")
        b=self.make("b","kivi meri")
        p=build_index([a,b])["candidate_pairs"][0]
        self.assertEqual(p["candidate_reasons"],["normalized_word_sequence"])
        self.assertEqual(p["relation"],"identical_normalized_word_sequence")

    def test_trigram_only(self):
        a=self.make("a","kivi meri tuuli yö")
        b=self.make("b","kivi meri tuuli päivä")
        p=build_index([a,b])["candidate_pairs"][0]
        self.assertEqual(p["candidate_reasons"],["within_line_trigrams"])
        self.assertEqual(p["relation"],"shared_within_line_trigrams")

    def test_multiplicity_and_deduplication(self):
        a=self.make("a","kivi meri\nkivi meri")
        b=self.make("b","kivi meri")
        c=self.make("c",a.read_text())
        with patch("klone.local_lyric_inverted_index._capture",wraps=_capture) as read:
            r=build_index([a,b,c,a])
        self.assertEqual(read.call_count,3)
        self.assertEqual(r["inventory"]["duplicate_selection_count"],2)
        self.assertEqual(r["index_statistics"]["normalized_lines"]["pair_visits"],1)
        p=r["candidate_pairs"][0]
        self.assertEqual(p["overlap"]["normalized_lines"]["shared_count"],1)
        self.assertEqual(p["overlap"]["normalized_lines"]["multiset_jaccard"],.5)

    def test_empty_and_word_only(self):
        a=self.make("a","[Verse]")
        b=self.make("b","kivi meri")
        c=self.make("c","kivi yö")
        r=build_index([a,b,c])
        self.assertEqual(r["candidate_pairs"],[])
        self.assertEqual(r["inventory"]["insufficient_content_pair_count"],2)
        self.assertEqual(r["inventory"]["noncandidate_nonempty_pair_count"],1)

    def test_order_and_privacy(self):
        a=self.make("a","salainen kivi")
        b=self.make("b","salainen kivi\nmeri")
        x=build_index([a,b])
        y=build_index([b,a])
        for k in x:
            if k!="selections":
                self.assertEqual(x[k],y[k])
        encoded=json.dumps(x)
        self.assertNotIn("salainen",encoded)
        self.assertNotIn(str(self.root),encoded)

    def test_capture_limits(self):
        a=self.make("a","kivi meri")
        for key,value in (("MAX_TOTAL_BYTES",1),("MAX_TOTAL_TOKENS",1),("MAX_SELECTIONS",0)):
            with patch("klone.local_lyric_inverted_index."+key,value):
                with self.assertRaises(ValueError):
                    build_index([a])

    def test_comparison_budgets(self):
        a=self.make("a","kivi\nmeri")
        b=self.make("b","kivi\nyö")
        for key in ("MAX_POSTING_PAIR_VISITS","MAX_CANDIDATES",
                    "MAX_TOTAL_LCS_CELLS","MAX_PAIR_TOKEN_VISITS"):
            with self.subTest(key=key),patch("klone.local_lyric_inverted_index."+key,0):
                with patch("klone.local_lyric_inverted_index._compare_captures") as compare:
                    with self.assertRaises(ValueError):
                        build_index([a,b])
                    compare.assert_not_called()

    def test_sparse_collection(self):
        paths=[self.make(str(i),"".join(letters))
               for i,letters in enumerate(itertools.islice(
                   itertools.product("abcdefghijklmnopqrstuvwxyz",repeat=3),100))]
        with patch("klone.local_lyric_inverted_index._compare_captures") as compare:
            r=build_index(paths)
            compare.assert_not_called()
        self.assertEqual(r["inventory"]["possible_pair_count"],4950)
        self.assertEqual(r["inventory"]["noncandidate_nonempty_pair_count"],4950)
        self.assertEqual(r["method"]["posting_pair_visits"],0)

    def test_cli_replay_and_failure(self):
        a=self.make("a","kivi meri")
        b=self.make("b","kivi meri\ntuuli")
        args=[sys.executable,"-m","klone.local_lyric_inverted_index",str(a),str(b)]
        x=subprocess.check_output(args)
        self.assertEqual(x,subprocess.check_output(args))
        self.assertEqual(json.loads(x),build_index([a,b]))
        b.unlink()
        r=subprocess.run(args,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")
