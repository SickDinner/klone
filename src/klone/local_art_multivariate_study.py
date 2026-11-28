"""Local descriptive multivariate artwork study; no quality or identity scores."""
from __future__ import annotations

import argparse
from itertools import combinations
import json
import math
import statistics
import wave

from PIL import Image
from .local_art_collection_statistics import (
    collection_statistics, METRICS, CORRELATION_ULP_LIMIT, _correlate,
)

MIN_RECORDS = 3


def _profile(group, metric_names=None):
    if metric_names is None:
        metric_names = METRICS[group["media_kind"]]
    rows = group["observations"]
    n = len(rows)
    features = []
    active = []
    columns = {}
    for name in metric_names:
        values = [r["values"][name] for r in rows]
        defined = [v for v in values if v is not None]
        f = {
            "metric": name, "defined_count": len(defined),
            "missing_count": n-len(defined), "status": "insufficient_records",
            "mean": None, "population_sd": None,
        }
        if n >= MIN_RECORDS:
            if len(defined) != n:
                f["status"] = "missing_values"
            else:
                mean = statistics.fmean(defined)
                sd = statistics.pstdev(defined)
                f.update(mean=mean, population_sd=sd)
                if max(defined) == min(defined):
                    f["status"] = "constant"
                elif max(defined)-min(defined) <= CORRELATION_ULP_LIMIT * math.ulp(max(map(abs,defined))):
                    f["status"] = "numerically_near_constant"
                else:
                    f["status"] = "included"
                    active.append(name)
                    columns[name] = [(v-mean)/sd for v in defined]
        features.append(f)

    vectors = [
        {"record_id": r["record_id"], "report_sha256": r["report_sha256"],
         "standardized_values": {k: columns[k][i] for k in active}}
        for i,r in enumerate(rows)
    ]
    pairs = []
    if active:
        for a,b in combinations(vectors,2):
            distance = math.sqrt(math.fsum(
                (a["standardized_values"][k]-b["standardized_values"][k])**2
                for k in active
            ) / len(active))
            pairs.append({
                "record_ids": [a["record_id"],b["record_id"]],
                "rms_standardized_distance": distance,
            })
    return {
        "media_kind": group["media_kind"],
        "context": group["context"],
        "record_count": n,
        "status": ("insufficient_records" if n < MIN_RECORDS else
                   "descriptive_distances" if active else "no_eligible_features"),
        "features": features,
        "included_metrics": active,
        "vectors": vectors,
        "pair_count": len(pairs),
        "possible_pair_count": n*(n-1)//2,
        "pairs": pairs,
        "correlations": [
            _correlate(rows,a,b)
            for a,b in combinations(metric_names,2)
        ],
    }


def multivariate_study(items):
    base = collection_statistics(items)
    return {
        "schema": "klone.local_art_multivariate_study.v1",
        "inventory": base["inventory"],
        "groups": [_profile(g) for g in base["groups"]],
        "method": {
            "minimum_group_records": MIN_RECORDS,
            "standardization": "group_mean_population_sd",
            "feature_selection": "complete_nonconstant_columns_only",
            "near_constant_ulp_limit": CORRELATION_ULP_LIMIT,
            "distance": "root_mean_square_of_standardized_feature_differences",
            "weighting": "equal_per_included_feature",
            "correlation": "pairwise_complete_pearson",
        },
        "source_statistics_sha256": _statistics_digest(base),
        "limitations": [
            "Explicitly selected local files only; byte-identical records deduplicated within media kind.",
            "Groups reuse V12.6 base metrics; audio grouped by sample rate and channel count. Image analysis sizes and audio durations may differ.",
            "Base image metrics assume sRGB, not ICC conversion; lyrics use written lexical patterns, not advanced Finnish rhyme networks.",
            "At least three records per group. Any missing value excludes the entire feature from distance calculation; no imputation.",
            "Constant and numerically near-constant features excluded using a 16-ULP span guard, not physical measurement uncertainty.",
            "Distances use one shared feature set per group, equal weights, group mean and population SD; not comparable across groups or collections.",
            "Correlated or redundant features can overweight particular aspects; no claim of independent dimensions.",
            "Zero distance means equality only in the included descriptors, not identity or perceptual equivalence.",
            "Correlation pairs use their own complete observations, so their denominators can differ from distance features.",
            "Small selected samples are descriptive only; no inference, clustering, quality ranking, personal profiling, raw media, network or persistent writes.",
        ],
    }


def _statistics_digest(report):
    from .local_creative_archive import _digest
    return _digest(report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", nargs=2, action="append", required=True,
                        metavar=("KIND","PATH"))
    args = parser.parse_args(argv)
    try:
        report = multivariate_study(args.item)
    except (OSError,ValueError,EOFError,wave.Error,Image.DecompressionBombError) as exc:
        parser.exit(2,"Multivariate study failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
