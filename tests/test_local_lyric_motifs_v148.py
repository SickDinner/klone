import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone.local_lyric_motifs import motif_study


class LocalLyricMotifsV148(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "manifest.json"

    def manifest(self, texts, statuses=None):
        rows = [{"source":"fixture","release_id":str(i),"title":"Private title",
                 "status": statuses[i] if statuses else ("missing" if t is None else "complete"),
                 "lyrics":t} for i,t in enumerate(texts)]
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":rows}),
                             encoding="utf-8")
        return self.path

    def test_analytic_counts(self):
        a="kivi meri kivi meri\nkivi meri\n"
        p=self.manifest([a,a,"kivi meri tuuli\n","kivi\nmeri\n",None],
                        ["complete","partial","complete","partial","missing"])
        r=motif_study(p,size=2,include_phrases=True)
        s=r["summary"]
        self.assertEqual(s["unique_text_count"],3)
        self.assertEqual(s["total_motif_occurrences"],6)
        self.assertEqual(s["distinct_motif_count"],3)
        self.assertEqual(s["cross_text_motif_count"],1)
        self.assertEqual(s["within_text_repeated_motif_count"],1)
        self.assertEqual(s["both_motif_count"],1)
        self.assertEqual(s["text_status_counts"],{"complete_only":1,"partial_only":1,"mixed":1})
        self.assertEqual(s["texts_without_motifs"],1)
        e=r["cross_text_examples"][0]
        self.assertEqual(e["normalized_phrase"],"kivi meri")
        self.assertEqual(e["occurrence_count"],4)
        self.assertEqual(e["text_support_count"],2)
        self.assertEqual(e["within_text_repeated_support_count"],1)
        self.assertEqual(sorted(x["occurrences"] for x in e["record_examples"]),[1,3])
        self.assertEqual(r["within_text_examples"],r["cross_text_examples"])
        self.assertEqual(sum(x["release_reference_count"] for x in r["records"]),4)

    def test_normalization_and_boundaries(self):
        p=self.manifest(["[Verse]\nKIVI, MERI!\nTuuli yö\n",
                         "[Chorus]\nkivi meri\ntuuli yö\n"])
        r=motif_study(p,size=2,include_phrases=True)
        self.assertEqual(r["summary"]["total_motif_occurrences"],4)
        self.assertEqual({x["normalized_phrase"] for x in r["cross_text_examples"]},
                         {"kivi meri","tuuli yö"})
        self.assertEqual(r["summary"]["within_text_repeated_motif_count"],0)

    def test_overlapping_occurrences(self):
        r=motif_study(self.manifest(["yö yö yö yö"]),size=3,include_phrases=True)
        self.assertEqual(r["summary"]["total_motif_occurrences"],2)
        self.assertEqual(r["within_text_examples"][0]["occurrence_count"],2)
        self.assertEqual(r["records"][0]["occurrences_of_repeated_motifs"],2)

    def test_cross_and_within_separate(self):
        r=motif_study(self.manifest(["a b a b\nc d","c d\ne f"]),size=2,
                      include_phrases=True)
        self.assertEqual(r["within_text_examples"][0]["normalized_phrase"],"a b")
        self.assertEqual(r["cross_text_examples"][0]["normalized_phrase"],"c d")
        self.assertEqual(r["summary"]["both_motif_count"],0)

    def test_missing_only(self):
        r=motif_study(self.manifest([None,None]))
        self.assertEqual(r["summary"]["unique_text_count"],0)
        self.assertEqual(r["summary"]["total_motif_occurrences"],0)
        self.assertEqual(r["cross_text_examples"],[])
        self.assertEqual(r["within_text_examples"],[])
        self.assertEqual(r["source_inventory"]["status_counts"]["missing"],2)

    def test_limits_and_ties(self):
        p=self.manifest(["c d\na b","a b\nc d"])
        r=motif_study(p,size=2,limit=1,include_phrases=True)
        self.assertEqual(r["cross_text_examples"][0]["normalized_phrase"],"a b")
        self.assertEqual(r["summary"]["cross_text_examples_omitted"],1)
        self.assertEqual(r["summary"]["cross_text_motif_count"],2)
        with patch("klone.local_lyric_motifs.MAX_DISTINCT_MOTIFS",1):
            with self.assertRaises(ValueError):
                motif_study(p,size=2)

    def test_record_example_limit(self):
        p=self.manifest(["kivi meri\n"+"!"*i for i in range(35)])
        r=motif_study(p,size=2)
        e=r["cross_text_examples"][0]
        self.assertEqual(e["text_support_count"],35)
        self.assertEqual(len(e["record_examples"]),32)
        self.assertEqual(e["record_examples_omitted"],3)
        self.assertEqual(e["occurrence_count"],35)

    def test_replay_and_privacy(self):
        p=self.manifest(["secret sample secret sample","secret sample"])
        raw=p.read_bytes()
        r=motif_study(p,size=2)
        self.assertEqual(r,motif_study(p,size=2))
        self.assertEqual(r["source_manifest_sha256"],hashlib.sha256(raw).hexdigest())
        serialized=json.dumps(r)
        self.assertNotIn("secret sample",serialized)
        self.assertNotIn("Private title",serialized)
        self.assertNotIn(str(self.root),serialized)
        self.assertEqual(p.read_bytes(),raw)
        self.assertEqual(list(self.root.iterdir()),[p])

    def test_invalid_arguments(self):
        p=self.manifest(["kivi meri"])
        for args in ({"size":1},{"size":6},{"size":True},{"limit":0},{"limit":101},
                     {"limit":False},{"include_phrases":1}):
            with self.subTest(args=args),self.assertRaises(ValueError):
                motif_study(p,**args)

    def test_cli(self):
        p=self.manifest(["kivi meri","kivi meri!"])
        args=[sys.executable,"-m","klone.local_lyric_motifs",str(p),"--size","2"]
        raw=subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertNotIn(b"kivi meri",raw)
        self.assertIn(b"kivi meri",subprocess.check_output(args+["--include-phrases"]))
        fail=subprocess.run(args+["--limit","0"],capture_output=True)
        self.assertEqual(fail.returncode,2)
        self.assertEqual(fail.stdout,b"")
