"""Descriptive statistics for explicitly selected local artwork collections.

Uses the existing V11.2–V11.4 analyzers in bounded batches. One observation
per distinct media kind and source-byte fingerprint; no cross-medium scores.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import statistics
import wave

from PIL import Image
from .local_creative_archive import creative_archive, MAX_ITEMS

MAX_SELECTIONS = 48
MIN_CORRELATION_N = 3
MIN_OUTLIER_N = 8
CORRELATION_ULP_LIMIT = 16

METRICS = {
    "image": ("mean_relative_luminance", "luminance_population_sd",
              "rgb_bin_entropy_bits", "occupied_rgb_bins",
              "left_right_luminance_reflection_error"),
    "audio": ("duration_seconds", "combined_channel_rms",
              "sampled_power_centroid_hz"),
    "lyrics": ("word_count", "lyric_line_count", "distinct_word_forms",
               "type_token_ratio", "repeated_normalized_line_fraction",
               "adjacent_initial_match_fraction",
               "distinct_end_word_suffix_match_fraction"),
}
CORRELATIONS = {
    "image": (("mean_relative_luminance", "luminance_population_sd"),
              ("rgb_bin_entropy_bits", "occupied_rgb_bins")),
    "audio": (("duration_seconds", "combined_channel_rms"),
              ("combined_channel_rms", "sampled_power_centroid_hz")),
    "lyrics": (("word_count", "distinct_word_forms"),
               ("word_count", "type_token_ratio"),
               ("repeated_normalized_line_fraction", "type_token_ratio")),
}


def _values(record):
    kind, r = record["media_kind"], record["report"]
    if kind == "image":
        return {k:r["metrics"][k] for k in METRICS[kind]}
    if kind == "audio":
        channels = r["channel_metrics"]
        return {
            "duration_seconds":r["source"]["duration_seconds"],
            "combined_channel_rms":math.sqrt(math.fsum(c["rms"]**2 for c in channels)/len(channels)),
            "sampled_power_centroid_hz":r["sampled_spectrum"]["power_centroid_hz"],
        }
    return {
        **{k:r["lexical_metrics"][k] for k in METRICS[kind]
           if k not in ("lyric_line_count","distinct_end_word_suffix_match_fraction")},
        "lyric_line_count":r["structure"]["lyric_line_count"],
        "distinct_end_word_suffix_match_fraction":r["line_end_metrics"]["distinct_end_word_suffix_match_fraction"],
    }


def _quantile(sorted_values, p):
    index = (len(sorted_values)-1)*p
    lo = math.floor(index)
    hi = math.ceil(index)
    return sorted_values[lo] + (index-lo)*(sorted_values[hi]-sorted_values[lo])


def _describe(rows, key):
    valid = [(r["record_id"], r["values"][key]) for r in rows
             if r["values"][key] is not None]
    x = sorted(v for _,v in valid)
    n = len(x)
    result = {"defined_count":n,"missing_count":len(rows)-n,
              "minimum":None,"q1":None,"median":None,"q3":None,"maximum":None,
              "mean":None,"population_sd":None,
              "outlier_screen":{"status":"insufficient_defined_observations",
                                "lower_fence":None,"upper_fence":None,"record_ids":[]}}
    if not n:
        return result
    q1,q3 = _quantile(x,.25),_quantile(x,.75)
    result.update(minimum=x[0],q1=q1,median=statistics.median(x),q3=q3,
                  maximum=x[-1],mean=statistics.fmean(x),population_sd=statistics.pstdev(x))
    if n >= MIN_OUTLIER_N:
        iqr = q3-q1
        if not iqr:
            result["outlier_screen"]["status"] = "zero_iqr"
        else:
            low,high = q1-1.5*iqr,q3+1.5*iqr
            result["outlier_screen"] = {
                "status":"descriptive_tukey_fences","lower_fence":low,"upper_fence":high,
                "record_ids":sorted(rid for rid,v in valid if v<low or v>high),
            }
    return result


def _correlate(rows, first, second):
    pairs = [(r["values"][first],r["values"][second]) for r in rows
             if r["values"][first] is not None and r["values"][second] is not None]
    n = len(pairs)
    result = {"metrics":[first,second],"paired_count":n,"excluded_count":len(rows)-n,
              "pearson_r":None,"status":"insufficient_pairs"}
    if n < MIN_CORRELATION_N:
        return result
    x,y = zip(*pairs)
    if min(x)==max(x) or min(y)==max(y):
        result["status"] = "constant_variable"
        return result
    # Numerical noise at the scale of a few representable float steps is
    # not evidence of meaningful variation. This is not a physical tolerance.
    if any(max(v)-min(v) <= CORRELATION_ULP_LIMIT * math.ulp(max(map(abs,v)))
           for v in (x,y)):
        result["status"] = "numerically_near_constant"
        return result
    result.update(pearson_r=statistics.correlation(x,y),status="descriptive_only")
    return result


def collection_statistics(items):
    items = list(items)
    if not 1 <= len(items) <= MAX_SELECTIONS:
        raise ValueError("select between 1 and 48 artwork files")
    if any(kind not in METRICS for kind,_ in items):
        raise ValueError("unsupported artwork kind")
    records = {}
    for i in range(0,len(items),MAX_ITEMS):
        archive = creative_archive(items[i:i+MAX_ITEMS])
        for record in archive["records"]:
            key = record["record_id"]
            if key in records and records[key]["report_sha256"] != record["report_sha256"]:
                raise ValueError("inconsistent report for repeated source across batches")
            records.setdefault(key,record)
    return _summarize_records(records, len(items))


def _summarize_records(records, selection_count):
    """Summarize already captured, deduplicated records without reopening files."""
    groups = defaultdict(list)
    for key,r in sorted(records.items()):
        kind = r["media_kind"]
        source = r["report"]["source"]
        context = (source["sample_rate_hz"],source["channels"]) if kind=="audio" else ()
        groups[(kind,context)].append({
            "record_id":key,"report_sha256":r["report_sha256"],"values":_values(r)
        })
    summaries = []
    for (kind,context),rows in sorted(groups.items()):
        summaries.append({
            "media_kind":kind,
            "context":dict(zip(("sample_rate_hz","channels"),context)) if kind=="audio" else {},
            "record_count":len(rows),
            "metrics":{k:_describe(rows,k) for k in METRICS[kind]},
            "correlations":[_correlate(rows,a,b) for a,b in CORRELATIONS[kind]],
            "observations":rows,
        })
    return {
        "schema":"klone.local_art_collection_statistics.v1",
        "inventory":{"selection_count":selection_count,"unique_record_count":len(records),
                     "duplicate_selection_count":selection_count-len(records),
                     "records_by_media_kind":dict(sorted(Counter(
                         r["media_kind"] for r in records.values()).items()))},
        "groups":summaries,
        "method":{"max_selections":MAX_SELECTIONS,"quartile_method":"linear_n_minus_one",
                  "standard_deviation":"population","minimum_correlation_pairs":MIN_CORRELATION_N,
                  "minimum_tukey_observations":MIN_OUTLIER_N,
                  "correlation_near_constant_ulp_limit":CORRELATION_ULP_LIMIT},
        "limitations":[
            "Explicit selections only; one observation per distinct media kind and raw-byte fingerprint.",
            "No automatic directory scan; invalid input aborts without a partial report.",
            "V11.2 image metrics assume sRGB and use bounded BOX thumbnails; ICC V12.5 metrics are not mixed into these statistics.",
            "V11.3 audio groups share sample rate and channel count; durations and sampled windows may differ.",
            "Audio RMS is the square root of the mean of squared channel RMS values; not perceived loudness.",
            "V11.4 lyric metrics use written word forms and suffixes, not phonetic rhyme; TTR is length-sensitive.",
            "All records equally weighted; missing values excluded per metric or correlation pair, never replaced with zero.",
            "Quartiles use linear interpolation at (n-1)*p; population SD describes only selected defined observations.",
            "Pearson correlations are descriptive, with at least three complete pairs and nonconstant variables; no causal or significance inference.",
            "Pearson correlation suppressed when either variable spans at most 16 ULPs at its maximum absolute magnitude; numerical guard, not a measurement uncertainty model.",
            "Tukey fences are descriptive screens for n>=8 and nonzero IQR, not anomaly verdicts.",
            "Selection is not necessarily representative; no cross-medium aggregation, quality ranking or personal profiling.",
            "No original media, raw lyrics, paths, network, persistent memory or production integration.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item",nargs=2,action="append",required=True,metavar=("KIND","PATH"))
    args = parser.parse_args(argv)
    try:
        report = collection_statistics(args.item)
    except (OSError,ValueError,EOFError,wave.Error,Image.DecompressionBombError) as exc:
        parser.exit(2,"Collection statistics failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
