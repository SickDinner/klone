"""Offline comparison of explicit artwork lightness judgments and numerical descriptors."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from PIL import Image
from .icc_art_color_study import analyze_icc_colors
from .local_creative_archive import _digest

MAX_TRIALS = 48
JUDGMENTS = ("first", "second", "equal", "unsure", "missing")


def lightness_study(trials, *, tolerance, observation_kind):
    """Each trial is (first image, second image, supplied judgment).

    The tolerance is a caller-selected numerical deadband in mean L* units,
    not a psychophysical threshold. The caller declares the observation origin.
    """
    if isinstance(tolerance,bool) or not isinstance(tolerance,(int,float)):
        raise ValueError("expected numeric tolerance")
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 100:
        raise ValueError("tolerance must be finite and between 0 and 100")
    if observation_kind not in ("synthetic","human_reported"):
        raise ValueError("declare synthetic or human_reported observations")
    trials = list(trials)
    if not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError("select between 1 and 48 trials")
    if any(j not in JUDGMENTS for _,_,j in trials):
        raise ValueError("invalid supplied judgment")
    cache, records = {}, {}

    def capture(path):
        key = str(Path(path))
        if key not in cache:
            r = analyze_icc_colors(Path(path))
            rid = "image:" + r["source"]["sha256"]
            digest = _digest(r)
            if rid in records and records[rid]["report_sha256"] != digest:
                raise ValueError("inconsistent report for repeated source")
            metric = r["icc_converted_srgb_metrics"]
            interpretation = "embedded_icc_converted" if metric is not None else "assumed_srgb"
            if metric is None:
                metric = r["assumed_srgb_metrics"]
            records[rid] = {
                "record_id":rid, "report_sha256":digest,
                "mean_lightness_lstar":metric["mean_lab_d65"][0],
                "interpretation":interpretation,
                "color_management":r["color_management"],
                "sampling":r["sampling"],
            }
            cache[key] = rid
        return records[cache[key]]

    rows = []
    counts = Counter()
    confusion = {k:{p:0 for p in JUDGMENTS[:3]} for k in JUDGMENTS[:3]}
    for index,(first,second,judgment) in enumerate(trials,1):
        a,b = capture(first),capture(second)
        delta = b["mean_lightness_lstar"]-a["mean_lightness_lstar"]
        predicted = "second" if delta > tolerance else "first" if delta < -tolerance else "equal"
        if judgment in ("unsure","missing"):
            status = judgment
        else:
            status = "agreement" if judgment == predicted else "disagreement"
            confusion[judgment][predicted] += 1
        counts[status] += 1
        rows.append({
            "trial_index":index,
            "record_ids":[a["record_id"],b["record_id"]],
            "same_source_bytes":a["record_id"] == b["record_id"],
            "delta_second_minus_first_lstar":delta,
            "descriptor_prediction":predicted,
            "supplied_judgment":judgment,
            "status":status,
        })
    comparable = counts["agreement"]+counts["disagreement"]
    return {
        "schema":"klone.art_lightness_observation.v1",
        "protocol":{
            "observation_kind":observation_kind,
            "metric":"sample_mean_cielab_d65_lightness",
            "tolerance_lstar":float(tolerance),
            "deadband_inclusive":True,
            "observation_origin_verified":False,
        },
        "inventory":{"trial_count":len(rows),"unique_image_count":len(records)},
        "records":[records[k] for k in sorted(records)],
        "trials":rows,
        "summary":{
            "agreement_count":counts["agreement"],
            "disagreement_count":counts["disagreement"],
            "unsure_count":counts["unsure"],
            "missing_count":counts["missing"],
            "comparable_count":comparable,
            "agreement_fraction":counts["agreement"]/comparable if comparable else None,
            "confusion_by_supplied_judgment":confusion,
        },
        "limitations":[
            "Caller supplies each image pair and judgment explicitly; no observer identifiers or inferred attributes.",
            "Synthetic judgments test accounting only; human_reported is a caller declaration, not independently verified.",
            "The numerical tolerance is chosen by the caller, not a measured just-noticeable difference.",
            "Mean sampled L* is not a model of perceived global brightness, contrast, preference or artistic quality.",
            "Uses converted ICC metrics when available, otherwise assumed sRGB; other PNG tags not applied.",
            "No calibrated display, controlled adaptation, randomization, or observer recruitment is provided.",
            "Repeated and reversed trials are retained; agreement is descriptive, not independent statistical evidence.",
            "Each selected path is captured once; no atomic cross-file snapshot.",
            "No original pixels, file paths, networking, persistent writes or production integration.",
        ],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trial",nargs=3,action="append",required=True,
                   metavar=("FIRST","SECOND","JUDGMENT"))
    p.add_argument("--tolerance",type=float,required=True)
    p.add_argument("--observation-kind",choices=("synthetic","human_reported"),required=True)
    args = p.parse_args(argv)
    try:
        r = lightness_study(args.trial,tolerance=args.tolerance,
                            observation_kind=args.observation_kind)
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        p.exit(2,"Lightness study failed: "+str(exc)+"\n")
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
