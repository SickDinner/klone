"""Controlled tests of descriptive multivariate artwork profiles."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
import wave

from PIL import Image
from klone.local_art_multivariate_study import _profile, multivariate_study, main
from klone.local_art_collection_statistics import METRICS, collection_statistics
from klone.local_creative_archive import _digest


def group(columns, kind="lyrics"):
    n = len(next(iter(columns.values())))
    return {
        "media_kind":kind, "context":{},
        "observations":[{
            "record_id":str(i), "report_sha256":str(i),
            "values":{k:columns[k][i] if k in columns else None for k in METRICS[kind]},
        } for i in range(n)],
    }


class LocalArtMultivariateStudyV135(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.items = []
        for i,n in enumerate((1,2,4)):
            p = self.root/f"private_{i}.txt"
            p.write_text("sana "*n,encoding="utf-8")
            self.items.append(("lyrics",p))

    def test_analytic_distances(self):
        r = _profile(group({"word_count":[1,2,3]}))
        self.assertEqual(r["included_metrics"],["word_count"])
        self.assertEqual(r["pair_count"],3)
        self.assertAlmostEqual(r["pairs"][0]["rms_standardized_distance"],math.sqrt(1.5))
        self.assertAlmostEqual(r["pairs"][1]["rms_standardized_distance"],math.sqrt(6))
        self.assertAlmostEqual(r["pairs"][2]["rms_standardized_distance"],math.sqrt(1.5))
        self.assertAlmostEqual(sum(v["standardized_values"]["word_count"] for v in r["vectors"]),0)

    def test_equal_feature_weights_and_scaling(self):
        a = _profile(group({"word_count":[1,2,3],"lyric_line_count":[3,2,1]}))
        b = _profile(group({"word_count":[10,20,30],"lyric_line_count":[300,200,100]}))
        self.assertEqual(a["included_metrics"],["word_count","lyric_line_count"])
        for x,y in zip(a["pairs"],b["pairs"]):
            self.assertAlmostEqual(x["rms_standardized_distance"],y["rms_standardized_distance"])
        self.assertAlmostEqual(a["pairs"][0]["rms_standardized_distance"],math.sqrt(1.5))

    def test_missing_column_not_imputed(self):
        r = _profile(group({"word_count":[1,2,3],"lyric_line_count":[2,None,4]}))
        f = {v["metric"]:v for v in r["features"]}
        self.assertEqual(f["lyric_line_count"]["status"],"missing_values")
        self.assertEqual(f["lyric_line_count"]["missing_count"],1)
        self.assertEqual(r["included_metrics"],["word_count"])
        self.assertEqual(len(r["vectors"]),3)

    def test_constant_and_roundoff(self):
        r = _profile(group({"duration_seconds":[1,2,3],
                            "combined_channel_rms":[.5,.5,.5],
                            "sampled_power_centroid_hz":[2000,math.nextafter(2000,math.inf),2000]},
                           "audio"))
        self.assertEqual(r["included_metrics"],["duration_seconds"])
        self.assertEqual([f["status"] for f in r["features"]],
                         ["included","constant","numerically_near_constant"])

    def test_insufficient_and_no_features(self):
        r = _profile(group({"word_count":[1,2]}))
        self.assertEqual(r["status"],"insufficient_records")
        self.assertEqual(r["possible_pair_count"],1)
        self.assertEqual(r["pairs"],[])
        r = _profile(group({"word_count":[1,1,1]}))
        self.assertEqual(r["status"],"no_eligible_features")
        self.assertEqual(r["pairs"],[])

    def test_distinct_records_zero_distance(self):
        r = _profile(group({"word_count":[1,1,3]}))
        self.assertEqual(r["pairs"][0]["record_ids"],["0","1"])
        self.assertEqual(r["pairs"][0]["rms_standardized_distance"],0)

    def test_full_correlation_accounting(self):
        r = _profile(group({"word_count":[1,2,3,4],"lyric_line_count":[2,4,None,8]}))
        self.assertEqual(len(r["correlations"]),21)
        c = r["correlations"][0]
        self.assertEqual(c["paired_count"],3)
        self.assertEqual(c["excluded_count"],1)
        self.assertAlmostEqual(c["pearson_r"],1)
        self.assertNotIn("lyric_line_count",r["included_metrics"])

    def test_deduplication_and_source_digest(self):
        items = self.items + self.items[:1]
        r = multivariate_study(items)
        self.assertEqual(r["inventory"]["unique_record_count"],3)
        self.assertEqual(r["inventory"]["duplicate_selection_count"],1)
        self.assertEqual(r["source_statistics_sha256"],_digest(collection_statistics(items)))
        self.assertEqual(r["groups"][0]["pair_count"],3)

    def test_group_separation(self):
        items = list(self.items)
        for i,(rate,amp) in enumerate(((8000,1000),(8000,2000),(8192,1000))):
            p = self.root/f"a{i}.wav"
            with wave.open(str(p),"wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(rate)
                f.writeframes(amp.to_bytes(2,"little",signed=True)*800)
            items.append(("audio",p))
        p = self.root/"image.png"
        Image.new("RGB",(4,4),"black").save(p)
        items.append(("image",p))
        groups = multivariate_study(items)["groups"]
        self.assertEqual([g["media_kind"] for g in groups],["audio","audio","image","lyrics"])
        self.assertEqual([g["record_count"] for g in groups],[2,1,1,3])
        self.assertEqual([g["pair_count"] for g in groups],[0,0,0,3])

    def test_cli_replay_privacy(self):
        args = [v for kind,p in self.items for v in ("--item",kind,str(p))]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(args),0)
        r = json.loads(out.getvalue())
        self.assertEqual(r,multivariate_study(self.items))
        self.assertEqual(r,multivariate_study(list(reversed(self.items))))
        self.assertNotIn("sana",out.getvalue())
        self.assertNotIn(str(self.root),out.getvalue())

    def test_cli_no_partial(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(["--item","lyrics",str(self.root/"missing.txt")])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
