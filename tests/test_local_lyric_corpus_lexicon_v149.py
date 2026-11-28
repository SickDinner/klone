import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone.local_lyric_corpus_lexicon import corpus_lexicon


class CorpusLexiconV149(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "manifest.json"

    def manifest(self, texts):
        rows = [{"source": "fixture", "release_id": str(i), "title": "Private title",
                 "status": "missing" if t is None else "complete", "lyrics": t}
                for i, t in enumerate(texts)]
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":rows}),
                             encoding="utf-8")
        return self.path

    def test_distribution(self):
        r = corpus_lexicon(self.manifest(["a a b c", "b d"]), include_words=True)
        s = r["summary"]
        self.assertEqual(s["word_count"],6)
        self.assertEqual(s["distinct_word_forms"],4)
        self.assertAlmostEqual(s["type_token_ratio"],4/6)
        self.assertEqual(s["hapax_form_count"],2)
        self.assertEqual(s["hapax_form_fraction"],.5)
        h = -2*(2/6)*math.log2(2/6)-2*(1/6)*math.log2(1/6)
        self.assertAlmostEqual(s["entropy_bits"],h)
        self.assertAlmostEqual(s["effective_vocabulary"],2**h)
        self.assertAlmostEqual(s["most_frequent_form_token_fraction"],1/3)
        self.assertEqual(s["collection_exclusive_form_count"],3)
        self.assertEqual(s["collection_shared_form_count"],1)
        self.assertEqual(r["common_form_examples"][0]["normalized_word"],"b")
        self.assertEqual(r["exclusive_form_examples"][0]["normalized_word"],"a")
        self.assertEqual(sum(x["collection_exclusive_form_count"] for x in r["records"]),3)
        self.assertEqual(sum(x["collection_exclusive_token_count"] for x in r["records"]),4)

    def test_duplicates_and_missing(self):
        r = corpus_lexicon(self.manifest(["kivi meri","kivi meri",None]))
        self.assertEqual(r["source_inventory"]["release_count"],3)
        self.assertEqual(r["summary"]["unique_text_count"],1)
        self.assertEqual(r["summary"]["word_count"],2)
        self.assertEqual(r["summary"]["collection_exclusive_form_count"],2)

    def test_normalization(self):
        r = corpus_lexicon(self.manifest(["[Verse 2]\nÄÄNI, a\u0308a\u0308ni!\n[Chorus]\n"]),
                           include_words=True)
        self.assertEqual(r["summary"]["word_count"],2)
        self.assertEqual(r["summary"]["distinct_word_forms"],1)
        self.assertEqual(r["common_form_examples"][0]["normalized_word"],"ääni")
        self.assertEqual(r["summary"]["entropy_bits"],0)
        self.assertEqual(r["summary"]["effective_vocabulary"],1)

    def test_moving_windows(self):
        r = corpus_lexicon(self.manifest(["a "*20+"\nb", "b "*20, "c"]))
        s = r["summary"]
        self.assertEqual(s["moving_ttr_defined_text_count"],2)
        self.assertEqual(s["moving_ttr_missing_text_count"],1)
        self.assertAlmostEqual(s["mean_of_text_moving_ttr"],.0625)
        a = next(x for x in r["records"] if x["word_count"]==21)
        self.assertEqual(a["moving_ttr"]["window_count"],2)
        self.assertAlmostEqual(a["moving_ttr"]["mean_type_token_ratio"],.075)
        short = next(x for x in r["records"] if x["word_count"]==1)
        self.assertEqual(short["moving_ttr"],{"window_count":0,"mean_type_token_ratio":None})

    def test_uniform_window(self):
        words = " ".join(chr(97+i) for i in range(20))
        r = corpus_lexicon(self.manifest([words]))
        self.assertEqual(r["summary"]["mean_of_text_moving_ttr"],1)
        self.assertAlmostEqual(r["summary"]["entropy_bits"],math.log2(20))
        self.assertAlmostEqual(r["summary"]["effective_vocabulary"],20)

    def test_all_missing(self):
        r = corpus_lexicon(self.manifest([None,None]))
        s = r["summary"]
        self.assertEqual(s["word_count"],0)
        self.assertEqual(s["distinct_word_forms"],0)
        for key in ("type_token_ratio","entropy_bits","effective_vocabulary",
                    "hapax_form_fraction","mean_of_text_moving_ttr",
                    "most_frequent_form_token_fraction"):
            self.assertIsNone(s[key])
        self.assertEqual(r["records"],[])
        self.assertEqual(r["common_form_examples"],[])

    def test_example_limits(self):
        p = self.manifest(["c b a"])
        r = corpus_lexicon(p,limit=1,include_words=True)
        self.assertEqual(r["common_form_examples"][0]["normalized_word"],"a")
        self.assertEqual(r["summary"]["common_examples_omitted"],2)
        self.assertEqual(r["summary"]["exclusive_examples_omitted"],2)
        with patch("klone.local_lyric_corpus_lexicon.MAX_DISTINCT_FORMS",2):
            with self.assertRaises(ValueError):
                corpus_lexicon(p)

    def test_privacy_replay(self):
        p = self.manifest(["secretword secretword","secretword otherword"])
        raw = p.read_bytes()
        r = corpus_lexicon(p)
        self.assertEqual(r,corpus_lexicon(p))
        self.assertEqual(r["source_manifest_sha256"],hashlib.sha256(raw).hexdigest())
        serialized = json.dumps(r)
        for value in ("secretword","otherword","Private title",str(self.root)):
            self.assertNotIn(value,serialized)
        self.assertEqual(p.read_bytes(),raw)
        self.assertEqual(list(self.root.iterdir()),[p])

    def test_invalid_arguments(self):
        p = self.manifest(["a b"])
        for args in ({"limit":0},{"limit":101},{"limit":True},{"include_words":1}):
            with self.subTest(args=args),self.assertRaises(ValueError):
                corpus_lexicon(p,**args)

    def test_cli(self):
        p = self.manifest(["kivi meri"])
        args = [sys.executable,"-m","klone.local_lyric_corpus_lexicon",str(p)]
        raw = subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertNotIn(b"kivi",raw)
        self.assertIn(b"kivi",subprocess.check_output(args+["--include-words"]))
        fail = subprocess.run(args+["--limit","0"],capture_output=True)
        self.assertEqual(fail.returncode,2)
        self.assertEqual(fail.stdout,b"")
