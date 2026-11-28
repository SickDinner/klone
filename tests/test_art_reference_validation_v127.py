"""Reference checks and regression tests for numerical correlation guards."""
from contextlib import redirect_stdout
import io
import json
import math
import unittest
from unittest.mock import patch

from klone.art_reference_validation import reference_validation, main, _rows
from klone.local_art_collection_statistics import _correlate, _describe


class ArtReferenceValidationV127(unittest.TestCase):
    def test_reference_inventory(self):
        r = reference_validation()
        self.assertEqual(r["status_counts"], {"passed":11})
        self.assertEqual(len({c["id"] for c in r["checks"]}),11)
        self.assertEqual(r["external_reference"]["observations"],
                         [10000001,10000003,10000002])

    def test_roundoff_suppression_preserves_values(self):
        x = (1,2,3,4)
        y = (2000.,math.nextafter(2000.,math.inf),2000.,
             math.nextafter(2000.,-math.inf))
        rows = _rows(x,y)
        r = _correlate(rows,"x","y")
        self.assertEqual(r["status"],"numerically_near_constant")
        self.assertIsNone(r["pearson_r"])
        self.assertGreater(_describe(rows,"y")["population_sd"],0)
        self.assertEqual([r["values"]["y"] for r in rows],list(y))

    def test_guard_applies_to_either_variable(self):
        tiny = (1.,math.nextafter(1.,math.inf),1.)
        for x,y in ((tiny,(1,2,3)),((1,2,3),tiny)):
            with self.subTest(x=x,y=y):
                self.assertEqual(_correlate(_rows(x,y),"x","y")["status"],
                                 "numerically_near_constant")

    def test_small_but_resolved_variation(self):
        for scale in (1e-12,1.,1e12):
            with self.subTest(scale=scale):
                r = _correlate(_rows((scale,2*scale,3*scale),(3,2,1)),"x","y")
                self.assertEqual(r["status"],"descriptive_only")
                self.assertAlmostEqual(r["pearson_r"],-1)

    def test_exact_constant_and_missing_status(self):
        self.assertEqual(_correlate(_rows((1,2,3),(0,0,0)),"x","y")["status"],
                         "constant_variable")
        self.assertEqual(_correlate(_rows((1,2,3),(0,None,0)),"x","y")["status"],
                         "insufficient_pairs")

    def test_guard_boundary(self):
        base = 2000.
        step = math.ulp(base)
        for width,status in ((16,"numerically_near_constant"),(17,"descriptive_only")):
            with self.subTest(width=width):
                r = _correlate(_rows((1,2,3),(base,base+step,base+width*step)),"x","y")
                self.assertEqual(r["status"],status)

    def test_deterministic_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(),0)
        self.assertEqual(json.loads(out.getvalue()),reference_validation())

    def test_failed_reference_visible(self):
        original = _describe
        def perturbed(rows,key):
            r = original(rows,key)
            r["mean"] = -1
            return r
        out = io.StringIO()
        with patch("klone.art_reference_validation._describe",side_effect=perturbed):
            with redirect_stdout(out):
                self.assertEqual(main(),1)
        r = json.loads(out.getvalue())
        self.assertEqual(r["status_counts"]["failed"],2)
