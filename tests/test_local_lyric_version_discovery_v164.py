import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO

from klone import local_lyric_version_discovery as study


class VersionDiscoveryV164(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"manifest.json"

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return study.version_discovery(self.path,**kw)

    def test_all_classes(self):
        pairs=[
            ("a b","A B!"),
            ("a b c","a\nb c"),
            ("a b\nc d","c d\na b"),
            ("a b\nc d","c d\na b\nz"),
            ("a b c d e","a b c d e f g h"),
            ("a b c d e","a b c x e"),
            ("a b c","a b c x y z q"),
            ("a b","a c"),
            ("a b","c d"),
        ]
        for kind,texts in zip(study.KINDS,pairs):
            with self.subTest(kind=kind):
                self.write(texts)
                r=self.build()
                self.assertEqual(r["summary"]["pair_kind_counts"][kind],1)
                self.assertEqual(sum(r["summary"]["pair_kind_counts"].values()),1)
                self.assertEqual(len(r["candidate_pairs"]),int(kind in study.SELECTED))

    def test_containment_direction(self):
        self.write(["a\nb","a\nb\nc"])
        r=self.build()
        p=r["candidate_pairs"][0]
        counts={x["record_id"]:x["lyric_line_count"] for x in r["records"]}
        self.assertEqual(p["kind"],"strict_line_containment")
        self.assertEqual([counts[x] for x in p["contained_to_container"]],[2,3])

    def test_multiplicity(self):
        self.write(["a\na","a\nb\nc"])
        r=self.build()
        self.assertEqual(r["summary"]["selected_pair_count"],0)
        self.assertEqual(r["summary"]["pair_kind_counts"]["other_shared_lines_or_trigrams"],1)
        self.write(["a\na","a\na\nb"])
        p=self.build()["candidate_pairs"][0]
        self.assertEqual(p["overlap"]["normalized_lines"]["shared_count"],2)
        self.assertEqual(p["kind"],"strict_line_containment")

    def test_components(self):
        self.write(["a\nb","a\nb\nc\nd","c\nd","z"])
        r=self.build()
        s=r["summary"]
        self.assertEqual(s["possible_pair_count"],6)
        self.assertEqual(s["selected_pair_count"],2)
        self.assertEqual(s["unselected_pair_count"],4)
        self.assertEqual(s["connected_text_count"],3)
        self.assertEqual(s["isolated_text_count"],1)
        self.assertEqual(s["component_count"],1)
        self.assertEqual(r["components"][0]["record_count"],3)
        self.assertEqual(sorted(x["selected_degree"] for x in r["records"]),[0,1,1,2])

    def test_duplicate_and_missing(self):
        self.write(["a b c","a b c","A B C",None])
        r=self.build()
        self.assertEqual(r["summary"]["unique_text_count"],2)
        self.assertEqual(r["summary"]["possible_pair_count"],1)
        self.assertEqual(r["summary"]["selected_pair_count"],1)
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        self.assertEqual(len(r["release_index"]),4)
        self.assertIsNone(r["release_index"][-1]["record_id"])
        self.assertIn([1,2],[x["release_selection_indices"] for x in r["records"]])

    def test_empty_and_single(self):
        for texts,n in (([None],0),(["a"],1)):
            self.write(texts)
            r=self.build()
            self.assertEqual(r["summary"]["unique_text_count"],n)
            self.assertEqual(r["summary"]["isolated_text_count"],n)
            self.assertEqual(r["summary"]["possible_pair_count"],0)
            self.assertEqual(r["components"],[])

    def test_privacy_and_replay(self):
        self.write(["salainen kissa","SALAINEN KISSA!"])
        before=self.path.read_bytes()
        r=self.build()
        self.assertEqual(r,self.build())
        self.assertEqual(before,self.path.read_bytes())
        for v in ("salainen","private-title","private-source",str(self.path)):
            self.assertNotIn(v,json.dumps(r))
        d=self.build(include_metadata=True)
        self.assertEqual(d["candidate_pairs"],r["candidate_pairs"])
        self.assertEqual(d["summary"],r["summary"])
        self.assertEqual(d["release_index"][0]["title"],"private-title")

    def test_capture_once(self):
        self.write(["a","b","c"])
        with patch.object(study,"_prepare",wraps=study._prepare) as capture:
            self.build()
        self.assertEqual(capture.call_count,1)

    def test_budgets(self):
        self.write(["a b c","A B C","A b C!"])
        for key in ("MAX_PAIRS","MAX_TOKEN_VISITS","MAX_CANDIDATES"):
            with patch.object(study,key,1),self.assertRaises(ValueError):
                self.build()
        with self.assertRaises(ValueError):
            self.build(include_metadata=1)

    def test_cli(self):
        self.write(["a b","A B"])
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),self.build())
        out=StringIO()
        with patch("sys.stdout",out),patch.object(study,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as e:
                study.main([str(self.path)])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(out.getvalue(),"")
