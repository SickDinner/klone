import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone import local_lyric_poetic_structure as study


class PoeticStructureV154(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"

    def manifest(self,*texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"fixture","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "complete","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")
        return self.path

    def test_boundaries(self):
        r = study.structure_study(self.manifest(
            "alku\n\n[Verse 2]\nkivi meri\n...\ntuuli\n[Bridge]\n[Outro]\nloppu"))
        x = r["records"][0]
        self.assertEqual(x["word_count"],5)
        self.assertEqual(x["lyric_line_count"],4)
        self.assertEqual([s["kind"] for s in x["sections"]],
                         ["unlabeled","verse","bridge","outro"])
        self.assertEqual(x["sections"][1]["supplied_number"],2)
        self.assertEqual(x["sections"][1]["header_line"],3)
        self.assertEqual(x["sections"][1]["stanza_ids"],[2,3])
        self.assertEqual(x["sections"][2]["lyric_line_count"],0)
        self.assertIsNone(x["sections"][2]["first_lyric_line"])
        self.assertEqual(len(x["stanzas"]),4)
        self.assertEqual(r["summary"]["empty_explicit_section_count"],1)

    def test_repetition_and_reorder(self):
        r = study.structure_study(self.manifest(
            "[Chorus]\nKIVI!\nmeri\n[Verse]\ntuuli\n"
            "[Chorus 2]\nkivi\n\nmeri\n[Chorus 3]\nmeri\nkivi"))
        x = r["records"][0]
        self.assertEqual(x["exact_section_groups"],[[1,3]])
        self.assertEqual(x["exact_stanza_groups"],[])
        c = x["successive_same_kind_comparisons"]
        self.assertEqual([v["section_ids"] for v in c],[[1,3],[3,4]])
        self.assertEqual([v["relation"] for v in c],["identical","reordered"])
        self.assertEqual([v["line_multiset_jaccard"] for v in c],[1,1])

    def test_multiplicity(self):
        r = study.structure_study(self.manifest(
            "[Chorus]\na\na\nb\n[Chorus]\na\nb\nb\nc"))
        c = r["records"][0]["successive_same_kind_comparisons"][0]
        self.assertEqual(c["relation"],"partial_overlap")
        self.assertEqual(c["shared_line_occurrences"],2)
        self.assertEqual(c["line_multiset_jaccard"],2/5)
        self.assertEqual(c["first_line_coverage"],2/3)
        self.assertEqual(c["second_line_coverage"],.5)

    def test_empty_skipped_and_disjoint(self):
        x = study.structure_study(self.manifest(
            "[Hook]\na\n[Hook]\n[Hook]\nb"))["records"][0]
        c = x["successive_same_kind_comparisons"][0]
        self.assertEqual(c["section_ids"],[1,3])
        self.assertEqual(c["relation"],"no_overlap")
        self.assertEqual(c["line_multiset_jaccard"],0)

    def test_unlabeled_and_unknown(self):
        r = study.structure_study(self.manifest("a\n\na\n[Unknown]\nb"))
        x = r["records"][0]
        self.assertEqual(len(x["sections"]),1)
        self.assertEqual(x["word_count"],4)
        self.assertEqual(r["summary"]["unlabeled_word_count"],4)
        self.assertEqual(r["summary"]["texts_with_explicit_headings"],0)
        self.assertEqual(x["successive_same_kind_comparisons"],[])

    def test_stanza_groups(self):
        r = study.structure_study(self.manifest("a\nb\n\na\nb"))
        self.assertEqual(r["records"][0]["exact_stanza_groups"],[[1,2]])
        self.assertEqual(r["summary"]["repeated_stanza_occurrences"],1)

    def test_duplicate_release_and_missing(self):
        r = study.structure_study(self.manifest("[Verse]\na","[Verse]\na",None))
        self.assertEqual(r["summary"]["unique_text_count"],1)
        self.assertEqual(r["summary"]["word_count"],1)
        self.assertEqual(r["records"][0]["release_reference_count"],2)
        self.assertEqual(r["source_inventory"]["status_counts"]["missing"],1)

    def test_missing_only(self):
        r = study.structure_study(self.manifest(None,None))
        self.assertEqual(r["summary"]["section_count"],0)
        self.assertEqual(r["summary"]["stanza_count"],0)
        self.assertEqual(r["records"],[])

    def test_privacy_and_budget(self):
        p = self.manifest("[Verse]\nsecretword\n\nsecretword")
        original = p.read_bytes()
        r = study.structure_study(p)
        self.assertEqual(r,study.structure_study(p))
        for value in ("secretword","private-title",str(p)):
            self.assertNotIn(value,json.dumps(r))
        self.assertEqual(p.read_bytes(),original)
        with patch.object(study,"MAX_BLOCKS",1),self.assertRaises(ValueError):
            study.structure_study(p)
        with patch.object(study,"MAX_OUTPUT_BYTES",1),self.assertRaises(SystemExit) as err:
            study.main([str(p)])
        self.assertEqual(err.exception.code,2)

    def test_cli(self):
        p = self.manifest("[Verse]\na")
        args = [sys.executable,"-m","klone.local_lyric_poetic_structure",str(p)]
        raw = subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertEqual(json.loads(raw),study.structure_study(p))
        p.write_text("{}")
        fail = subprocess.run(args,capture_output=True)
        self.assertEqual(fail.returncode,2)
        self.assertEqual(fail.stdout,b"")
