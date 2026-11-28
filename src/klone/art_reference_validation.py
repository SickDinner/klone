"""Offline reference checks for selected descriptive artwork statistics.

NumAcc1 is an external published numerical benchmark. The other cases
are independent analytic examples, not human-observer experiments.
"""
from __future__ import annotations

import json
import math
from collections import Counter

from .local_art_collection_statistics import _describe, _correlate

NIST_SOURCE = "https://www.itl.nist.gov/div898/strd/univ/data/NumAcc1.dat"
NIST_CERTIFIED = "https://www.itl.nist.gov/div898/strd/univ/certvalues/numacc1.html"
NUMACC1 = (10000001, 10000003, 10000002)


def _rows(x, y=None):
    return [{"record_id":str(i+1),
             "values":{"x":v,"y":None if y is None else y[i]}}
            for i,v in enumerate(x)]


def reference_validation():
    checks = []

    def check(name, observed, expected, source, tolerance=0):
        if isinstance(expected, (int,float)) and not isinstance(expected,bool):
            passed = isinstance(observed,(int,float)) and math.isclose(
                observed,expected,rel_tol=0,abs_tol=tolerance)
        else:
            passed = observed == expected
        checks.append({"id":name,"observed":observed,"expected":expected,
                       "absolute_tolerance":tolerance,"reference":source,
                       "status":"passed" if passed else "failed"})

    nist = _describe(_rows(NUMACC1),"x")
    check("nist_numacc1_mean",nist["mean"],10000002,NIST_CERTIFIED)
    # NIST certifies sample SD = 1, so population SD = sqrt(2/3).
    check("nist_numacc1_population_sd",nist["population_sd"],
          math.sqrt(2/3),NIST_CERTIFIED,1e-12)
    check("nist_numacc1_sample_sd_reconstructed",
          nist["population_sd"]*math.sqrt(3/2),1,NIST_CERTIFIED,1e-12)

    for name,x,y,expected in (
        ("positive_linear",(1,2,3,4),(2,4,6,8),1),
        ("negative_linear",(1,2,3,4),(8,6,4,2),-1),
        ("orthogonal_centered",(-1,0,1),(1,-2,1),0),
    ):
        r = _correlate(_rows(x,y),"x","y")
        check(name,r["pearson_r"],expected,"analytic centered-vector example",1e-12)

    near = _correlate(_rows((1,2,3,4),(
        2000.,math.nextafter(2000.,math.inf),2000.,
        math.nextafter(2000.,-math.inf))),"x","y")
    check("roundoff_only_status",near["status"],"numerically_near_constant",
          "one-ULP perturbation of constant 2000 Hz")
    check("roundoff_only_undefined",near["pearson_r"],None,
          "one-ULP perturbation of constant 2000 Hz")

    rows = _rows((1,2,3,4),(2,None,6,8))
    paired = _correlate(rows,"x","y")
    check("pairwise_complete_count",paired["paired_count"],3,"explicit missing value")
    check("pairwise_complete_r",paired["pearson_r"],1,"explicit missing value",1e-12)
    check("missing_not_zero",_describe(_rows((None,0,2)),"x")["mean"],1,
          "analytic mean of two defined values")

    return {"schema":"klone.art_reference_validation.v1",
            "checks":checks,"status_counts":dict(sorted(Counter(
                c["status"] for c in checks).items())),
            "external_reference":{"dataset":"NIST StRD NumAcc1",
                "data_url":NIST_SOURCE,"certified_values_url":NIST_CERTIFIED,
                "observations":list(NUMACC1),"certified_sample_mean":10000002,
                "certified_sample_sd":1},
            "limitations":[
                "One published numerical dataset, plus analytic examples; not independent empirical artwork validation.",
                "NIST sample standard deviation is converted to population standard deviation for the comparison.",
                "NIST lag-one autocorrelation is not tested; Pearson correlation examples are analytic.",
                "The 16-ULP guard rejects near-constant numerical variation, not all physically insignificant variation.",
                "No claim of artistic quality, perceptual validity or generalization to unselected works.",
                "No network at runtime, source media, personal inference or production integration."
            ]}


def main():
    report = reference_validation()
    print(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False))
    return 1 if report["status_counts"].get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
