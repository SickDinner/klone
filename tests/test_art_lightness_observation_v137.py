from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageCms
from klone.art_lightness_observation import lightness_study, main
from klone.icc_art_color_study import analyze_icc_colors


class ArtLightnessObservationV137(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dark = self.make("dark.png",0)
        self.light = self.make("light.png",255)
        self.gray = self.make("gray.png",128)

    def make(self,name,value,**kwargs):
        p = self.root/name
        Image.new("RGB",(8,8),(value,)*3).save(p,**kwargs)
        return p

    def study(self,trials,tolerance=1,kind="synthetic"):
        return lightness_study(trials,tolerance=tolerance,observation_kind=kind)

    def test_direction_and_reverse(self):
        r = self.study([(self.dark,self.light,"second"),
                        (self.light,self.dark,"first")])
        self.assertEqual([t["descriptor_prediction"] for t in r["trials"]],["second","first"])
        self.assertEqual(r["summary"]["agreement_fraction"],1)
        self.assertAlmostEqual(r["trials"][0]["delta_second_minus_first_lstar"],100,delta=1e-4)
        self.assertAlmostEqual(r["trials"][1]["delta_second_minus_first_lstar"],-100,delta=1e-4)

    def test_equal_and_inclusive_deadband(self):
        a = self.study([(self.dark,self.gray,"second")])
        delta = a["trials"][0]["delta_second_minus_first_lstar"]
        r = self.study([(self.dark,self.gray,"equal"),
                        (self.gray,self.dark,"equal")],delta)
        self.assertEqual([t["descriptor_prediction"] for t in r["trials"]],["equal","equal"])

    def test_disagreement_and_confusion(self):
        r = self.study([(self.dark,self.light,"first"),
                        (self.dark,self.light,"second"),
                        (self.gray,self.gray,"equal")])
        s = r["summary"]
        self.assertEqual(s["agreement_count"],2)
        self.assertEqual(s["disagreement_count"],1)
        self.assertEqual(s["comparable_count"],3)
        self.assertEqual(s["agreement_fraction"],2/3)
        self.assertEqual(s["confusion_by_supplied_judgment"]["first"]["second"],1)
        self.assertTrue(r["trials"][-1]["same_source_bytes"])

    def test_unsure_missing_not_disagreement(self):
        r = self.study([(self.dark,self.light,"unsure"),
                        (self.light,self.dark,"missing")])
        s = r["summary"]
        self.assertEqual(s["unsure_count"],1)
        self.assertEqual(s["missing_count"],1)
        self.assertEqual(s["comparable_count"],0)
        self.assertIsNone(s["agreement_fraction"])
        self.assertEqual(s["disagreement_count"],0)

    def test_cache_and_duplicate_bytes(self):
        copy = self.root/"copy.png"
        copy.write_bytes(self.dark.read_bytes())
        with patch("klone.art_lightness_observation.analyze_icc_colors",
                   wraps=analyze_icc_colors) as analyze:
            r = self.study([(self.dark,self.light,"second"),
                            (self.dark,copy,"equal"),
                            (self.light,self.dark,"first")])
        self.assertEqual(analyze.call_count,3)
        self.assertEqual(r["inventory"],{"trial_count":3,"unique_image_count":2})

    def test_icc_interpretation(self):
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        tagged = self.make("tagged.png",128,icc_profile=icc)
        r = self.study([(self.gray,tagged,"equal")])
        self.assertEqual({x["interpretation"] for x in r["records"]},
                         {"embedded_icc_converted","assumed_srgb"})
        self.assertEqual(r["summary"]["agreement_count"],1)

    def test_observation_origin(self):
        r = self.study([(self.dark,self.light,"second")],kind="human_reported")
        self.assertEqual(r["protocol"]["observation_kind"],"human_reported")
        self.assertFalse(r["protocol"]["observation_origin_verified"])

    def test_invalid_protocol(self):
        t = [(self.dark,self.light,"second")]
        for bad in (-1,101,float("nan"),float("inf"),True,"1"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.study(t,bad)
        for trials in ([],t*49,[(self.dark,self.light,"unknown")]):
            with self.subTest(trials=len(trials)),self.assertRaises(ValueError):
                self.study(trials)
        with self.assertRaises(ValueError):
            self.study(t,kind="verified_human")

    def test_replay_privacy(self):
        t = [(self.dark,self.light,"second")]
        a = self.study(t)
        self.assertEqual(a,self.study(t))
        raw = json.dumps(a,allow_nan=False)
        self.assertNotIn(str(self.root),raw)
        self.assertNotIn("dark.png",raw)

    def test_cli(self):
        args = ["--observation-kind","synthetic","--tolerance","1","--trial",
                str(self.dark),str(self.light),"second"]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(args),0)
        self.assertEqual(json.loads(out.getvalue()),self.study([(self.dark,self.light,"second")]))
        args[-2] = str(self.root/"absent.png")
        out = io.StringIO()
        with redirect_stdout(out),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main(args)
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
