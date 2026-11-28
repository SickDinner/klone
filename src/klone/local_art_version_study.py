"""Descriptive comparison of explicitly ordered versions of one artwork."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import wave

from PIL import Image
from .local_creative_archive import creative_archive, _digest, MAX_ITEMS
from .local_art_comparison import _compare_records
from .finnish_rhyme_network import rhyme_network
from .finnish_syllable_study import analyze_syllables


def _lyric_details(path, record):
    syllables = analyze_syllables(path)
    rhymes = rhyme_network(path)
    for report in (syllables, rhymes):
        if report["source"]["sha256"] != record["source_sha256"]:
            raise ValueError("lyric version changed during analysis")
    s = syllables["summary"]
    r = rhymes["inventory"]
    complete = s["unestimated_word_count"] == 0
    return {
        "sources": [
            {"schema": p["schema"], "report_sha256": _digest(p)}
            for p in (syllables, rhymes)
        ],
        "metrics": {
            "estimated_word_count": s["estimated_word_count"],
            "unestimated_word_count": s["unestimated_word_count"],
            "flagged_word_count": s["flagged_word_count"],
            "whole_text_primary_syllables": s["candidate_syllables_in_estimated_words"] if complete else None,
            "whole_text_alternate_syllables": s["alternate_syllables_in_estimated_words"] if complete else None,
            "rhyme_candidate_edges": r["candidate_edge_count"],
            "rhyme_connected_occurrences": r["connected_occurrence_count"],
            "rhyme_connected_occurrence_fraction": r["connected_occurrence_fraction"],
            "rhyme_component_count": r["nontrivial_component_count"],
        },
    }


def version_study(kind, paths):
    """Caller order is the only version order; retain repeated selections."""
    paths = list(paths)
    if not 2 <= len(paths) <= MAX_ITEMS:
        raise ValueError("select between 2 and 12 artwork versions")
    archive = creative_archive([(kind, path) for path in paths])
    records = {r["record_id"]: r for r in archive["records"]}
    ordered = [records[s["record_id"]] for s in archive["selections"]]
    details = {}
    seen_paths = {}
    for path, record in zip(paths, ordered):
        key = str(path)
        if key in seen_paths and seen_paths[key] != record["source_sha256"]:
            raise ValueError("repeated version path changed during analysis")
        seen_paths[key] = record["source_sha256"]
        if kind == "lyrics" and record["record_id"] not in details:
            details[record["record_id"]] = _lyric_details(path, record)

    versions = []
    first_seen = {}
    for index, record in enumerate(ordered, 1):
        rid = record["record_id"]
        versions.append({
            "version_index": index,
            "record_id": rid,
            "first_occurrence_version": first_seen.setdefault(rid, index),
            "lyric_details": details.get(rid),
        })

    def transition(i, j):
        a, b = ordered[i-1], ordered[j-1]
        comparison = _compare_records(a, b)
        advanced = []
        if kind == "lyrics":
            x, y = (details[r["record_id"]]["metrics"] for r in (a, b))
            for metric, before in x.items():
                after = y[metric]
                defined = before is not None and after is not None
                advanced.append({
                    "metric": metric, "first": before, "second": after,
                    "unit": "fraction" if metric.endswith("_fraction") else "count",
                    "status": "comparable" if defined else "undefined",
                    "delta_second_minus_first": after-before if defined else None,
                })
        return {
            "first_version": i,
            "second_version": j,
            "comparison": comparison,
            "advanced_lyric_metrics": advanced,
            "base_status_counts": dict(sorted(Counter(m["status"] for m in comparison["metrics"]).items())),
        }

    adjacent = [transition(i, i+1) for i in range(1, len(ordered))]
    return {
        "schema": "klone.local_art_version_study.v1",
        "media_kind": kind,
        "versions": versions,
        "inventory": {
            "version_count": len(versions),
            "unique_source_count": len(records),
            "repeated_source_count": len(versions)-len(records),
            "adjacent_transition_count": len(adjacent),
            "unchanged_adjacent_count": sum(t["comparison"]["same_source_bytes"] for t in adjacent),
        },
        "adjacent_transitions": adjacent,
        "first_to_last": adjacent[0] if len(ordered) == 2 else transition(1,len(ordered)),
        "archive": archive,
        "limitations": [
            "Order and common artwork membership are asserted by the caller, not established by timestamps, filenames or similarity.",
            "Repeated byte-identical selections remain separate version positions; no inferred reversion or authorship.",
            "Adjacent and first-to-last comparisons reuse captured base records and inherit their context gates.",
            "Advanced lyric reports are analyzed once per unique source and checked against the captured source fingerprint; no atomic filesystem snapshot.",
            "Advanced lyric metrics use their own tokenization and written Finnish candidates, not verified pronunciation.",
            "Incomplete whole-text syllable totals and undefined fractions remain null; counts depend on text length.",
            "Advanced report hashes identify derived content; they are not signatures. Only selected advanced summaries are included.",
            "No aesthetic ranking, automatic discovery, persistent revision store, raw media, raw lyrics, network or production integration.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("image","audio","lyrics"))
    parser.add_argument("versions", nargs="+", type=Path)
    args = parser.parse_args(argv)
    try:
        report = version_study(args.kind, args.versions)
    except (OSError, ValueError, EOFError, wave.Error, Image.DecompressionBombError) as exc:
        parser.exit(2, "Version study failed: " + str(exc) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
