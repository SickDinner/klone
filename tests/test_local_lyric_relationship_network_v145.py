import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klone.local_lyric_inverted_index import build_index
from klone.local_lyric_relationship_network import relationship_network


class LocalLyricRelationshipNetworkV145(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def make(self,name,content):
        p=self.root/name
        p.write_text(content,encoding="utf-8")
        return p

    def record_id(self,p):
        return "lyrics:"+hashlib.sha256(p.read_bytes()).hexdigest()

    def test_transitive_not_clique(self):
        a=self.make("a","kivi meri")
        b=self.make("b","kivi meri\ntuuli yö")
        c=self.make("c","tuuli yö")
        r=relationship_network([a,b,c])
        self.assertEqual(len(r["components"]),1)
        comp=r["components"][0]
        self.assertEqual(comp["record_count"],3)
        self.assertEqual(comp["direct_edge_count"],2)
        self.assertEqual(comp["nonedge_pair_count"],1)
        self.assertFalse(comp["all_pairs_directly_linked"])
        self.assertEqual(r["summary"]["within_component_nonedge_pair_count"],1)

    def test_containment_not_chronology(self):
        a=self.make("a","kivi meri\nkivi meri")
        b=self.make("b","tuuli yö\nkivi meri\nkivi meri")
        r=relationship_network([b,a])
        e=r["edges"][0]
        self.assertEqual(e["kind"],"strict_line_multiset_containment")
        self.assertEqual(e["contained_to_container"],[self.record_id(a),self.record_id(b)])
        self.assertFalse(r["method"]["chronological_direction_inferred"])
        self.assertFalse(r["method"]["automatic_merge"])

    def test_partial_multiplicity(self):
        a=self.make("a","kivi meri\nkivi meri")
        b=self.make("b","kivi meri\ntuuli yö")
        e=relationship_network([a,b])["edges"][0]
        self.assertEqual(e["kind"],"partial_line_overlap")
        self.assertIsNone(e["contained_to_container"])

    def test_phrase_only(self):
        a=self.make("a","kivi meri tuuli yö")
        b=self.make("b","kivi meri tuuli päivä")
        e=relationship_network([a,b])["edges"][0]
        self.assertEqual(e["kind"],"phrase_overlap_only")
        self.assertIsNone(e["contained_to_container"])

    def test_independent_equivalence(self):
        a=self.make("a","kivi meri\ntuuli yö")
        b=self.make("b","KIVI MERI!\ntuuli yö")
        c=self.make("c","tuuli yö\nkivi meri")
        d=self.make("d","kivi meri tuuli yö")
        g=relationship_network([a,b,c,d])["equivalence_groups"]
        self.assertEqual(g["normalized_word_sequence"],
                         [sorted(map(self.record_id,[a,b,d]))])
        self.assertEqual(g["normalized_line_multiset"],
                         [sorted(map(self.record_id,[a,b,c]))])

    def test_relation_priority_does_not_hide_line_equivalence(self):
        a=self.make("a","kivi\nkivi kivi")
        b=self.make("b","kivi kivi\nkivi")
        r=relationship_network([a,b])
        self.assertEqual(r["edges"][0]["kind"],"same_written_word_sequence")
        for groups in r["equivalence_groups"].values():
            self.assertEqual(groups,[sorted(map(self.record_id,[a,b]))])

    def test_empty_isolate_and_duplicates(self):
        a=self.make("a","kivi")
        b=self.make("b","[Verse]")
        c=self.make("c","kivi")
        r=relationship_network([a,b,c,a])
        self.assertEqual(r["isolated_nonempty_record_ids"],[self.record_id(a)])
        self.assertEqual(r["empty_record_ids"],[self.record_id(b)])
        self.assertEqual(r["source_index_inventory"]["duplicate_selection_count"],2)
        self.assertEqual(r["summary"]["record_count"],2)
        self.assertEqual(r["components"],[])
        self.assertEqual(r["edges"],[])

    def test_provenance_and_degrees(self):
        paths=[self.make("a","kivi"),self.make("b","kivi\nmeri"),
               self.make("c","meri"),self.make("d","yö")]
        index=build_index(paths)
        with patch("klone.local_lyric_relationship_network.build_index",
                   return_value=index) as build:
            r=relationship_network(paths)
            build.assert_called_once_with(paths)
        digest=hashlib.sha256(json.dumps(index,sort_keys=True,ensure_ascii=True,
                                        separators=(",",":"),allow_nan=False).encode()).hexdigest()
        self.assertEqual(r["source_index_sha256"],digest)
        self.assertEqual(sum(x["candidate_degree"] for x in r["records"]),2*len(r["edges"]))
        for e,p in zip(r["edges"],index["candidate_pairs"]):
            for k in ("record_ids","overlap","line_order","candidate_reasons"):
                self.assertEqual(e[k],p[k])
            self.assertEqual(e["source_relation"],p["relation"])

    def test_order_and_privacy(self):
        a=self.make("a","salainen kivi")
        b=self.make("b","salainen kivi\nmeri")
        x=relationship_network([a,b])
        y=relationship_network([b,a])
        for k in x:
            if k not in ("selections","source_index_sha256"):
                self.assertEqual(x[k],y[k])
        encoded=json.dumps(x)
        self.assertNotIn("salainen",encoded)
        self.assertNotIn(str(self.root),encoded)

    def test_cli_replay_and_failure(self):
        a=self.make("a","kivi")
        b=self.make("b","kivi\nmeri")
        args=[sys.executable,"-m","klone.local_lyric_relationship_network",str(a),str(b)]
        x=subprocess.check_output(args)
        self.assertEqual(x,subprocess.check_output(args))
        self.assertEqual(json.loads(x),relationship_network([a,b]))
        b.unlink()
        r=subprocess.run(args,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")
