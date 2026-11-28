"""Descriptive exact phrase recurrence in an explicitly selected lyric archive."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import heapq

from .local_lyric_archive_import import _prepare, _json
from .local_art_lyrics_study import SECTION, _words

MAX_DISTINCT_MOTIFS = 250000
MAX_EXAMPLES = 100
MAX_RECORD_EXAMPLES = 32


def _motifs(data, size):
    result = Counter()
    for line in data.decode("utf-8-sig").splitlines():
        if SECTION.fullmatch(line.strip()):
            continue
        words = _words(line)
        result.update(tuple(words[i:i+size]) for i in range(len(words)-size+1))
    return result


def motif_study(manifest, *, size=3, limit=20, include_phrases=False):
    if type(size) is not int or not 2 <= size <= 5:
        raise ValueError("motif size must be an integer from 2 to 5")
    if type(limit) is not int or not 1 <= limit <= MAX_EXAMPLES:
        raise ValueError("example limit must be an integer from 1 to 100")
    if type(include_phrases) is not bool:
        raise ValueError("include_phrases must be boolean")
    return _from_prepared(*_prepare(manifest), size=size, limit=limit, include_phrases=include_phrases)


def _from_prepared(catalog, objects, *, size=3, limit=20, include_phrases=False):
    statuses = defaultdict(set)
    refs = Counter()
    for row in catalog["releases"]:
        if row["record_id"] is not None:
            statuses[row["record_id"]].add(row["status"])
            refs[row["record_id"]] += 1
    counts = Counter()
    support = Counter()
    repeated_support = Counter()
    records = []
    for digest, (data, _) in sorted(objects.items()):
        record_id = "lyrics:" + digest
        local = _motifs(data, size)
        counts.update(local)
        if len(counts) > MAX_DISTINCT_MOTIFS:
            raise ValueError("distinct motif budget exceeded")
        support.update(local.keys())
        repeated = {k: n for k, n in local.items() if n >= 2}
        repeated_support.update(repeated.keys())
        records.append({"record_id": record_id,
                        "supplied_statuses": sorted(statuses[record_id]),
                        "release_reference_count": refs[record_id],
                        "motif_occurrences": sum(local.values()),
                        "distinct_motif_count": len(local),
                        "repeated_motif_count": len(repeated),
                        "occurrences_of_repeated_motifs": sum(repeated.values())})
    # Rankings use exact counts; lexical order resolves ties, not interpretation.
    cross = heapq.nsmallest(limit, (k for k in counts if support[k] >= 2),
                            key=lambda k: (-support[k], -counts[k], k))
    within = heapq.nsmallest(limit, (k for k in counts if repeated_support[k]),
                              key=lambda k: (-repeated_support[k], -counts[k], k))
    selected = set(cross) | set(within)
    examples = defaultdict(list)
    # Reuse captured bytes, not a second filesystem read. Retain bounded examples.
    if selected:
        for digest, (data, _) in sorted(objects.items()):
            local = _motifs(data, size)
            for key in selected.intersection(local):
                if len(examples[key]) < MAX_RECORD_EXAMPLES:
                    examples[key].append({"record_id": "lyrics:" + digest,
                                          "occurrences": local[key]})
    def describe(keys):
        result = []
        for rank, key in enumerate(keys, 1):
            row = {"rank": rank, "occurrence_count": counts[key],
                   "text_support_count": support[key],
                   "within_text_repeated_support_count": repeated_support[key],
                   "record_examples": examples[key],
                   "record_examples_omitted": support[key] - len(examples[key])}
            if include_phrases:
                row["normalized_phrase"] = " ".join(key)
            result.append(row)
        return result
    cross_count = sum(n >= 2 for n in support.values())
    within_count = len(repeated_support)
    status_groups = Counter(
        "mixed" if len(r["supplied_statuses"]) > 1
        else r["supplied_statuses"][0] + "_only" for r in records)
    return {
        "schema": "klone.local_lyric_motifs.v1",
        "source_manifest_sha256": catalog["manifest_sha256"],
        "source_inventory": catalog["inventory"],
        "method": {"ngram_size": size, "cross_line_ngrams": False,
                   "normalization": "V14.2 exact written normalization",
                   "unit": "unique_exact_utf8_text",
                   "include_phrases": include_phrases,
                   "example_limit_per_ranking": limit,
                   "record_example_limit_per_motif": MAX_RECORD_EXAMPLES,
                   "max_distinct_motifs": MAX_DISTINCT_MOTIFS},
        "summary": {"unique_text_count": len(records),
                    "texts_with_motifs": sum(r["motif_occurrences"] > 0 for r in records),
                    "texts_without_motifs": sum(r["motif_occurrences"] == 0 for r in records),
                    "text_status_counts": {k: status_groups[k] for k in ("complete_only","partial_only","mixed")},
                    "total_motif_occurrences": sum(counts.values()),
                    "distinct_motif_count": len(counts),
                    "cross_text_motif_count": cross_count,
                    "within_text_repeated_motif_count": within_count,
                    "both_motif_count": sum(support[k] >= 2 for k in repeated_support),
                    "cross_text_examples_omitted": cross_count - len(cross),
                    "within_text_examples_omitted": within_count - len(within)},
        "records": records,
        "cross_text_examples": describe(cross),
        "within_text_examples": describe(within),
        "limitations": [
            "Exact contiguous normalized word sequences within lines, with overlapping occurrences counted.",
            "No semantic, morphological, phonetic or psychological interpretation; common phrases can recur by chance.",
            "Exact-byte duplicates count once. Distinct byte versions may still have identical normalized content.",
            "Partial texts are included as supplied; missing texts have no observations. Status is not independently verified.",
            "Rankings overlap; example truncation does not change aggregate counts.",
            "Default output omits phrase strings and release metadata; hashes are identifiers, not anonymization.",
            "Explicit local manifest only; no network, source writes or automatic merging.",
        ],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--size", type=int, default=3)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--include-phrases", action="store_true")
    a = p.parse_args(argv)
    try:
        report = motif_study(a.manifest, size=a.size, limit=a.limit, include_phrases=a.include_phrases)
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Lyric motif study failed: " + str(exc) + "\n")
    print(_json(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
