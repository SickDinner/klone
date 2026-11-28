"""Bounded descriptive study of explicitly selected local Finnish lyric texts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .local_creative_archive import creative_archive, MAX_ITEMS
from .local_art_collection_statistics import MAX_SELECTIONS, _values, _describe
from .local_art_version_study import _lyric_details
from .local_art_multivariate_study import _profile

EXTENT = ("word_count", "lyric_line_count", "distinct_word_forms",
          "whole_text_primary_syllables", "rhyme_candidate_edges",
          "rhyme_component_count")
RELATIVE = ("type_token_ratio", "repeated_normalized_line_fraction",
            "adjacent_initial_match_fraction", "distinct_end_word_suffix_match_fraction",
            "primary_syllables_per_syllable_token",
            "flagged_syllable_token_fraction", "rhyme_connected_occurrence_fraction")
COVERAGE = ("syllable_token_count", "unestimated_word_count",
            "estimated_syllable_token_fraction")


def _ratio(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator else None


def corpus_study(paths):
    paths = [Path(p) for p in paths]
    if not 1 <= len(paths) <= MAX_SELECTIONS:
        raise ValueError("select between 1 and 48 lyric texts")
    records, details, seen_paths = {}, {}, {}
    for offset in range(0, len(paths), MAX_ITEMS):
        batch = paths[offset:offset+MAX_ITEMS]
        archive = creative_archive([("lyrics", p) for p in batch])
        lookup = {r["record_id"]: r for r in archive["records"]}
        for path, selection in zip(batch, archive["selections"]):
            rid = selection["record_id"]
            r = lookup[rid]
            key = str(path)
            if key in seen_paths and seen_paths[key] != rid:
                raise ValueError("repeated lyric path changed during analysis")
            seen_paths[key] = rid
            if rid in records:
                if r["report_sha256"] != records[rid]["report_sha256"]:
                    raise ValueError("inconsistent repeated lyric report")
            else:
                details[rid] = _lyric_details(path, r)
                records[rid] = r

    rows = []
    for rid,r in sorted(records.items()):
        d = details[rid]
        advanced = d["metrics"]
        tokens = advanced["estimated_word_count"] + advanced["unestimated_word_count"]
        values = {
            **_values(r), **advanced,
            "syllable_token_count": tokens,
            "estimated_syllable_token_fraction": _ratio(advanced["estimated_word_count"],tokens),
            "flagged_syllable_token_fraction": _ratio(advanced["flagged_word_count"],tokens),
            "primary_syllables_per_syllable_token": _ratio(advanced["whole_text_primary_syllables"],tokens),
        }
        rows.append({
            "record_id":rid, "report_sha256":r["report_sha256"],
            "advanced_sources":d["sources"],
            "values":values,
        })
    group = {"media_kind":"lyrics","context":{},"observations":rows}
    views = []
    for name, metrics in (("extent",EXTENT),("relative",RELATIVE)):
        profile = _profile(group, metrics)
        views.append({
            "view":name, "profile":profile,
            "descriptive_statistics":{k:_describe(rows,k) for k in metrics},
        })
    return {
        "schema":"klone.finnish_lyric_corpus.v1",
        "inventory":{
            "selection_count":len(paths), "unique_record_count":len(records),
            "duplicate_selection_count":len(paths)-len(records),
        },
        "observations":rows,
        "views":views,
        "coverage_statistics":{k:_describe(rows,k) for k in COVERAGE},
        "limitations":[
            "Explicitly selected local text files only, up to 48 selections; no automatic discovery or language detection.",
            "Caller selects Finnish lyrics. Distinct raw-byte fingerprints are separate observations, not necessarily distinct compositions.",
            "Base lexical and Finnish syllable tokenizers intentionally differ; syllable ratios use syllable token counts.",
            "Whole-text syllable totals and per-token syllable averages are undefined when any token is unestimated.",
            "Relative features remain length-sensitive, particularly type-token ratio; separation from extent is not statistical independence.",
            "Rhyme edges and components are written candidates, not verified pronunciation or artistic quality.",
            "Each view uses V13.5 complete, nonconstant feature columns and at least three observations; distances are not comparable between views.",
            "Coverage statistics are diagnostic; coverage metrics are not added to either distance space. Flagged fraction in relative view describes rule applicability, not quality.",
            "Advanced report fingerprints must match captured base source; no atomic filesystem snapshot.",
            "No author inference, quality ranking, raw lyrics, filenames, network, persistent database or production integration.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("texts",nargs="+",type=Path)
    args = parser.parse_args(argv)
    try:
        r = corpus_study(args.texts)
    except (OSError, ValueError) as exc:
        parser.exit(2,"Lyric corpus failed: "+str(exc)+"\n")
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
