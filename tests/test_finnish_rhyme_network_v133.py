"""Controlled tests for written rhyme occurrence networks."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from klone.finnish_rhyme_network import rhyme_network, main
from klone.finnish_poetry_patterns import analyze_poetry, _analyze_poetry


class FinnishRhymeNetworkV133(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"private_lyrics.txt"

    def study(self, text):
        self.path.write_text(text,encoding="utf-8")
        return rhyme_network(self.path)

    def test_transitive_not_clique(self):
        r = self.study("kantaa rantaa kantaa\n")
        c, = r["components"]
        self.assertEqual(c["positions"],[[1,1],[1,2],[1,3]])
        self.assertEqual(c["edge_count"],2)
        self.assertAlmostEqual(c["edge_density"],2/3)
        self.assertEqual(c["edges_by_kind"]["two_nuclei"],2)
        self.assertEqual(r["pair_accounting"]["within_line"]["counts"]["identical_word"],1)

    def test_scopes_share_component(self):
        r = self.study("kantaa rantaa\nkantaa\n")
        c, = r["components"]
        self.assertEqual(c["positions"],[[1,1],[1,2],[2,1]])
        self.assertEqual(c["edges_by_scope"],{"within_line":1,"line_end":1})

    def test_stanza_separation(self):
        r = self.study("kantaa\n\nrantaa\n[Chorus]\nkantaa\n")
        self.assertEqual(r["components"],[])
        self.assertEqual(r["inventory"]["occurrences_without_candidate_edge"],3)

    def test_distance_limit(self):
        r = self.study("kantaa\nkivi\nyö\nsumu\nrantaa\n")
        self.assertEqual(r["inventory"]["candidate_edge_count"],0)

    def test_full_counts_beyond_examples(self):
        r = self.study(" ".join(["kantaa","rantaa"]*12))
        c, = r["components"]
        self.assertEqual(c["node_count"],24)
        self.assertEqual(c["edge_count"],144)
        self.assertEqual(len(r["edge_examples"]),128)
        self.assertTrue(r["edge_examples_truncated"])
        self.assertEqual(r["pair_accounting"]["within_line"]["counts"]["identical_word"],132)

    def test_disconnected_components_and_isolates(self):
        r = self.study("kantaa rantaa kivi\n\nhumina suhina\n")
        self.assertEqual([c["node_count"] for c in r["components"]],[2,2])
        self.assertEqual(r["inventory"]["connected_occurrence_count"],4)
        self.assertEqual(r["inventory"]["occurrences_without_candidate_edge"],1)
        self.assertEqual(r["inventory"]["connected_occurrence_fraction"],.8)

    def test_unsupported_and_empty(self):
        r = self.study("vaa'an soi\n")
        self.assertEqual(r["inventory"]["candidate_edge_count"],0)
        self.assertEqual(r["pair_accounting"]["within_line"]["counts"]["unestimated"],1)
        self.assertEqual(self.study("[Verse]\n")["inventory"]["connected_occurrence_fraction"],None)

    def test_accounting_and_legacy_report(self):
        r = self.study("kaikuva vaikuva kantaa rantaa\nmaa saa\n")
        events = []
        p = analyze_poetry(self.path)
        self.assertEqual(_analyze_poetry(self.path,on_candidate=events.append),p)
        self.assertEqual(len(events),r["inventory"]["candidate_edge_count"])
        for scope,key in (("within_line","within_line_pairs"),("line_end","line_end_pairs")):
            self.assertEqual(r["pair_accounting"][scope],p[key])
            self.assertEqual(sum(c["edges_by_scope"][scope] for c in r["components"]),
                             p[key]["distinct_word_candidates"])
        for c in r["components"]:
            self.assertEqual(sum(c["edges_by_kind"].values()),c["edge_count"])
            self.assertLessEqual(c["flagged_edge_count"],c["edge_count"])
            self.assertLessEqual(c["edge_density"],1)

    def test_cli_replay_privacy(self):
        r = self.study("kantaa rantaa\n")
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        self.assertEqual(r,rhyme_network(self.path))
        self.assertEqual(r["source"]["sha256"],before)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),before)
        self.assertNotIn("kantaa",out.getvalue())
        self.assertNotIn(str(self.path),out.getvalue())

    def test_cli_missing_no_partial(self):
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.path)])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
