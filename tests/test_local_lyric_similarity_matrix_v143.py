import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klone.local_lyric_similarity import compare_lyrics
from klone.local_lyric_similarity_matrix import similarity_matrix, _capture


class LyricSimilarityMatrixV143(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def make(self,name,content):
        path = self.root / name
        path.write_text(content,encoding="utf-8")
        return path

    def test_accounting_and_deduplication(self):
        a=self.make("a","kivi meri")
        b=self.make("b","kivi meri")
        c=self.make("c","kivi meri\ntuuli")
        with patch("klone.local_lyric_similarity_matrix._capture",wraps=_capture) as read:
            r=similarity_matrix([a,b,c,a])
        self.assertEqual(read.call_count,3)
        self.assertEqual(r["inventory"]["selection_count"],4)
        self.assertEqual(r["inventory"]["unique_record_count"],2)
        self.assertEqual(r["inventory"]["duplicate_selection_count"],2)
        self.assertEqual(r["inventory"]["pair_count"],1)
        self.assertEqual(r["selections"][0]["record_id"],r["selections"][1]["record_id"])
        self.assertEqual(r["selections"][0]["record_id"],r["selections"][3]["record_id"])

    def test_direction_and_symmetry(self):
        a=self.make("a","kivi meri")
        b=self.make("b","kivi meri\ntuuli")
        r=similarity_matrix([a,b])
        ids=r["matrix_record_ids"]
        i,j=[ids.index(s["record_id"]) for s in r["selections"]]
        m=r["matrices"]
        self.assertEqual(m["normalized_lines_jaccard"][i][j],.5)
        self.assertEqual(m["normalized_lines_jaccard"][j][i],.5)
        self.assertEqual(m["normalized_lines_coverage"][i][j],1)
        self.assertEqual(m["normalized_lines_coverage"][j][i],.5)
        self.assertEqual(m["line_order_coverage"][i][j],1)
        self.assertEqual(m["line_order_coverage"][j][i],.5)

    def test_pair_equivalence(self):
        paths=[self.make("a","kivi meri tuuli"),self.make("b","meri kivi tuuli"),
               self.make("c","kivi meri tuuli\npimeä yö")]
        r=similarity_matrix(paths)
        lookup={s["record_id"]:p for s,p in zip(r["selections"],paths)}
        self.assertEqual(len(r["pairs"]),3)
        for pair in r["pairs"]:
            a,b=map(lookup.__getitem__,pair["record_ids"])
            self.assertEqual(pair["report"],compare_lyrics(a,b))
        self.assertEqual(sum(r["inventory"]["relation_counts"].values()),3)

    def test_order_independent_matrices(self):
        a=self.make("a","kivi meri")
        b=self.make("b","tuuli yö")
        x=similarity_matrix([a,b])
        y=similarity_matrix([b,a])
        for k in ("inventory","records","matrices","pairs","matrix_record_ids","method"):
            self.assertEqual(x[k],y[k])
        self.assertNotEqual(x["selections"],y["selections"])

    def test_empty_and_short_diagonal(self):
        a=self.make("a","[Verse]")
        b=self.make("b","kivi")
        r=similarity_matrix([a,b])
        i,j=[r["matrix_record_ids"].index(s["record_id"]) for s in r["selections"]]
        m=r["matrices"]
        self.assertIsNone(m["words_jaccard"][i][i])
        self.assertIsNone(m["words_coverage"][i][j])
        self.assertEqual(m["words_coverage"][j][i],0)
        self.assertEqual(m["words_jaccard"][i][j],0)
        self.assertEqual(m["words_jaccard"][j][j],1)
        self.assertIsNone(m["within_line_trigrams_jaccard"][j][j])
        self.assertIsNone(m["line_order_coverage"][i][i])

    def test_single_record(self):
        a=self.make("a","kivi meri tuuli")
        r=similarity_matrix([a])
        self.assertEqual(r["pairs"],[])
        self.assertEqual(r["matrices"]["within_line_trigrams_jaccard"],[[1.0]])

    def test_selection_limits(self):
        a=self.make("a","kivi")
        for paths in ([],[a]*49):
            with self.assertRaises(ValueError):
                similarity_matrix(paths)

    def test_token_budget(self):
        a=self.make("a","kivi meri")
        b=self.make("b","kivi meri")
        with patch("klone.local_lyric_similarity_matrix.MAX_COLLECTION_TOKENS",3):
            with self.assertRaisesRegex(ValueError,"token limit"):
                similarity_matrix([a,b])
            self.assertEqual(similarity_matrix([a,a])["inventory"]["unique_record_count"],1)

    def test_aggregate_lcs_budget(self):
        a=self.make("a","kivi\nmeri")
        b=self.make("b","yö\ntuuli")
        with patch("klone.local_lyric_similarity_matrix.MAX_COLLECTION_LCS_CELLS",3):
            with patch("klone.local_lyric_similarity_matrix._compare_captures") as compare:
                with self.assertRaisesRegex(ValueError,"LCS work limit"):
                    similarity_matrix([a,b])
                compare.assert_not_called()

    def test_cli_replay_and_privacy(self):
        a=self.make("a","yksityinensana kivi")
        b=self.make("b","yksityinensana meri")
        args=[sys.executable,"-m","klone.local_lyric_similarity_matrix",str(a),str(b)]
        x=subprocess.check_output(args)
        self.assertEqual(x,subprocess.check_output(args))
        self.assertEqual(json.loads(x),similarity_matrix([a,b]))
        self.assertNotIn(b"yksityinensana",x)
        self.assertNotIn(str(self.root).encode(),x)
        self.assertEqual(a.read_text(),"yksityinensana kivi")
        b.unlink()
        bad=subprocess.run(args,capture_output=True)
        self.assertEqual(bad.returncode,2)
        self.assertEqual(bad.stdout,b"")
