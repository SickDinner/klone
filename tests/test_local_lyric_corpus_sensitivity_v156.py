from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone import local_lyric_corpus_sensitivity as study
from klone.local_lyric_archive_import import _prepare
from klone.local_lyric_corpus_lexicon import _tokens, _moving_ttr, _distribution


class CorpusSensitivityV156(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"

    def manifest(self,*rows):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","title":"private-title","release_id":str(i),
             "status":status,"lyrics":lyrics} for i,(status,lyrics) in enumerate(rows)]}),
            encoding="utf-8")
        return self.path

    def test_scenarios(self):
        p = self.manifest(("complete","a a b"),("partial","a a b"),
                          ("complete","b c"),("partial","d"),("missing",None))
        r = study.sensitivity_study(p)
        s = r["scenarios"]
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        for name,n,tokens,forms,hapax in (
                ("all_unique",3,6,4,2),("any_complete_unique",2,5,3,1),
                ("complete_only_unique",1,2,2,2),("present_release_weighted",4,9,4,2)):
            with self.subTest(name=name):
                v = s[name]
                self.assertEqual(v["analysis_unit_count"],n)
                self.assertEqual(v["metrics"]["word_count"],tokens)
                self.assertEqual(v["metrics"]["distinct_word_forms"],forms)
                self.assertEqual(v["metrics"]["hapax_form_count"],hapax)
        self.assertEqual(s["present_release_weighted"]["delta_from_all_unique"]["word_count"],3)
        self.assertEqual(s["all_unique"]["delta_from_all_unique"]["type_token_ratio"],0)

    def test_omission_matches_direct(self):
        rng = random.Random(156)
        texts = [" ".join(rng.choice("abcdefghi") for _ in range(n)) for n in range(1,41)]
        p = self.manifest(*[("complete",t) for t in texts])
        r = study.sensitivity_study(p)
        _,objects = _prepare(p)
        for row in r["leave_one_out_records"]:
            digest = row["omitted_record_id"].split(":")[1]
            c = Counter()
            moving = []
            for key,(data,_) in sorted(objects.items()):
                if key==digest:
                    continue
                words = _tokens(data)
                c.update(words)
                value = _moving_ttr(words)["mean_type_token_ratio"]
                if value is not None:
                    moving.append(value)
            direct = _distribution(c)
            direct["mean_of_text_moving_ttr"] = sum(moving)/len(moving) if moving else None
            for k,v in row["remaining_metrics"].items():
                with self.subTest(record=digest,metric=k):
                    if direct[k] is None:
                        self.assertIsNone(v)
                    else:
                        self.assertAlmostEqual(v,direct[k],places=10)

    def test_hapax_transitions(self):
        p = self.manifest(("complete","a a b c"),("partial","a b b d"))
        r = study.sensitivity_study(p)
        for row in r["leave_one_out_records"]:
            self.assertEqual(row["remaining_metrics"]["word_count"],4)
            self.assertEqual(row["remaining_metrics"]["distinct_word_forms"],3)
            self.assertEqual(row["remaining_metrics"]["hapax_form_count"],2)
        self.assertEqual(r["scenarios"]["all_unique"]["metrics"]["hapax_form_count"],2)

    def test_missing_only(self):
        r = study.sensitivity_study(self.manifest(("missing",None)))
        self.assertEqual(r["leave_one_out_records"],[])
        for v in r["scenarios"].values():
            self.assertEqual(v["analysis_unit_count"],0)
            self.assertEqual(v["metrics"]["word_count"],0)
            self.assertIsNone(v["metrics"]["entropy_bits"])
        self.assertIsNone(r["leave_one_out_ranges"]["word_count"]["maximum"])

    def test_single_and_constant(self):
        r = study.sensitivity_study(self.manifest(("complete","a a")))
        x = r["leave_one_out_records"][0]["remaining_metrics"]
        self.assertEqual(x["word_count"],0)
        self.assertIsNone(x["type_token_ratio"])
        self.assertIsNone(x["effective_vocabulary"])
        r = study.sensitivity_study(self.manifest(("complete","a a"),("complete","b b")))
        for x in r["leave_one_out_records"]:
            self.assertEqual(x["remaining_metrics"]["entropy_bits"],0)
            self.assertEqual(x["remaining_metrics"]["effective_vocabulary"],1)

    def test_moving_weighting(self):
        a = "a "*20
        b = " ".join(chr(97+i) for i in range(20))
        r = study.sensitivity_study(self.manifest(("complete",a),("complete",a),
            ("partial",b),("complete","z")))
        s = r["scenarios"]
        self.assertAlmostEqual(s["all_unique"]["metrics"]["mean_of_text_moving_ttr"],.525)
        self.assertAlmostEqual(s["present_release_weighted"]["metrics"]["mean_of_text_moving_ttr"],1.1/3)
        self.assertEqual(s["any_complete_unique"]["moving_ttr_defined_unit_count"],1)
        self.assertEqual(s["complete_only_unique"]["metrics"]["mean_of_text_moving_ttr"],.05)

    def test_ranges(self):
        r = study.sensitivity_study(self.manifest(("complete","a a"),("partial","b c d")))
        x = r["leave_one_out_ranges"]["word_count"]
        self.assertEqual(x,{"defined_count":2,"undefined_count":0,"minimum":2,
                           "maximum":3,"max_absolute_delta":3})
        x = r["leave_one_out_ranges"]["mean_of_text_moving_ttr"]
        self.assertEqual(x["undefined_count"],2)
        self.assertIsNone(x["minimum"])

    def test_partial_only_and_mixed(self):
        r = study.sensitivity_study(self.manifest(("partial","a"),("complete","a"),("partial","b")))
        s = r["scenarios"]
        self.assertEqual(s["any_complete_unique"]["metrics"]["word_count"],1)
        self.assertEqual(s["complete_only_unique"]["metrics"]["word_count"],0)
        self.assertIsNone(s["complete_only_unique"]["metrics"]["entropy_bits"])
        self.assertEqual(sorted(x["release_reference_count"] for x in r["leave_one_out_records"]),[1,2])

    def test_privacy_replay(self):
        p = self.manifest(("complete","privateword sana"),("partial","sana"))
        before = p.read_bytes()
        r = study.sensitivity_study(p)
        self.assertEqual(r,study.sensitivity_study(p))
        self.assertEqual(before,p.read_bytes())
        for v in ("privateword","private-source","private-title",str(p)):
            self.assertNotIn(v,json.dumps(r))

    def test_budgets(self):
        p = self.manifest(("complete","a b"))
        with patch.object(study,"MAX_DISTINCT_FORMS",1),self.assertRaises(ValueError):
            study.sensitivity_study(p)
        with patch.object(study,"MAX_OUTPUT_BYTES",1),self.assertRaises(SystemExit) as e:
            study.main([str(p)])
        self.assertEqual(e.exception.code,2)

    def test_cli(self):
        p = self.manifest(("complete","a b"),("partial","b"))
        args = [sys.executable,"-m","klone.local_lyric_corpus_sensitivity",str(p)]
        raw = subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertEqual(json.loads(raw),study.sensitivity_study(p))
        p.write_text("{}")
        result = subprocess.run(args,capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b"")
