import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO

from klone import local_lyric_written_rhythm as study


class WrittenRhythmV166(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"manifest.json"
        self.write(["kissa maa\nkoira maa\nbbb maa\nmaa\n\nmaa\n[Chorus]\nmaa",None])

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return study.rhythm_study(self.path,**kw)

    def test_exact_accounting(self):
        s=self.build()["summary"]
        self.assertEqual(s["word_count"],9)
        self.assertEqual(s["estimated_word_count"],8)
        self.assertEqual(s["unestimated_word_count"],1)
        self.assertEqual(s["primary_syllables_in_estimated_words"],10)
        self.assertEqual(s["lyric_line_count"],6)
        self.assertEqual(s["stanza_count"],3)
        self.assertEqual(s["complete_line_count"],5)
        self.assertEqual(s["incomplete_line_count"],1)
        self.assertEqual(s["primary_complete_line_distribution"]["histogram"],{"1":3,"3":2})

    def test_incomplete_boundaries(self):
        r=self.build(include_lines=True)
        rows=r["records"][0]["line_metrics"]
        self.assertEqual([x["source_line"] for x in rows],[1,2,3,4,6,8])
        self.assertEqual([x["stanza_id"] for x in rows],[1,1,1,1,2,3])
        self.assertIsNone(rows[2]["complete_primary_syllables"])
        self.assertEqual(rows[2]["primary_syllables_in_estimated_words"],1)
        t=r["summary"]["primary_transitions"]
        self.assertEqual(t["adjacent_pair_count"],3)
        self.assertEqual(t["eligible_pair_count"],1)
        self.assertEqual(t["unestimated_pair_count"],2)
        self.assertEqual(t["equal_count"],1)
        self.assertEqual(t["equal_fraction"],1)

    def test_signed_transitions(self):
        self.write(["maa\nkissa\nmaa\nmaa"])
        t=self.build()["summary"]["primary_transitions"]
        self.assertEqual(t["signed_change_histogram"],{"-1":1,"0":1,"1":1})
        self.assertEqual(t["equal_count"],1)
        self.assertEqual(t["increasing_count"],1)
        self.assertEqual(t["decreasing_count"],1)
        self.assertAlmostEqual(t["mean_absolute_change"],2/3)

    def test_alternate_rule(self):
        self.write(["rakkautta\nkissa maa"])
        s=self.build()["summary"]
        self.assertEqual(s["alternate_word_count"],1)
        self.assertEqual(s["complete_line_alternate_changed_count"],1)
        self.assertEqual(s["primary_complete_line_distribution"]["histogram"],{"3":2})
        self.assertEqual(s["alternate_complete_line_distribution"]["histogram"],{"3":1,"4":1})
        self.assertEqual(s["primary_transitions"]["equal_count"],1)
        self.assertEqual(s["alternate_transitions"]["decreasing_count"],1)

    def test_duplicate_and_cache(self):
        self.write(["kissa maa kissa","kissa maa kissa","maa",None])
        with patch.object(study,"syllabify_word",wraps=study.syllabify_word) as call:
            r=self.build()
        self.assertEqual(call.call_count,2)
        self.assertEqual(r["summary"]["syllabifier_call_count"],2)
        self.assertEqual(r["summary"]["unique_text_count"],2)
        self.assertEqual(r["summary"]["word_count"],4)
        self.assertEqual(r["summary"]["primary_transitions"]["adjacent_pair_count"],0)

    def test_undefined(self):
        for texts,n in (([None],0),(["bbb"],1)):
            self.write(texts)
            s=self.build()["summary"]
            self.assertEqual(s["unique_text_count"],n)
            self.assertIsNone(s["primary_complete_line_distribution"]["mean"])
            self.assertIsNone(s["primary_transitions"]["equal_fraction"])
        self.assertIsNone(study._estimate("a"*256)[0])

    def test_distribution(self):
        s=study._stats([1,2,3])
        self.assertEqual(s["mean"],2)
        self.assertEqual(s["median"],2)
        self.assertAlmostEqual(s["population_sd"],(2/3)**.5)

    def test_privacy_replay(self):
        self.write(["salainen sana"])
        before=self.path.read_bytes()
        r=self.build()
        self.assertEqual(r,self.build())
        self.assertEqual(before,self.path.read_bytes())
        d=self.build(include_lines=True)
        self.assertEqual(r["summary"],d["summary"])
        self.assertNotIn("line_metrics",r["records"][0])
        for term in ("salainen","private-title","private-source",str(self.path)):
            self.assertNotIn(term,json.dumps(d))

    def test_record_accounting(self):
        self.write(["maa\nkissa","koira\nmaa",None])
        s=self.build()["summary"]
        self.assertEqual(s["primary_transitions"]["adjacent_pair_count"],2)
        self.assertEqual(s["primary_transitions"]["increasing_count"],1)
        self.assertEqual(s["primary_transitions"]["decreasing_count"],1)
        self.assertEqual(s["stanza_count"],2)

    def test_budgets_and_cli(self):
        for key in ("MAX_FORMS","MAX_LINE_RECORDS"):
            with patch.object(study,key,1),self.assertRaises(ValueError):
                self.build()
        with self.assertRaises(ValueError):
            self.build(include_lines=1)
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.path),"--include-lines"]),0)
        self.assertEqual(json.loads(out.getvalue()),self.build(include_lines=True))
        out=StringIO()
        with patch("sys.stdout",out),patch.object(study,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as e:
                study.main([str(self.path)])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(out.getvalue(),"")
