"""Local corpus lexical statistics over explicitly supplied lyric manifests."""
from __future__ import annotations

import argparse
from collections import Counter
import heapq
import math

from .local_lyric_archive_import import _prepare, _json
from .local_art_lyrics_study import SECTION, _words

MAX_DISTINCT_FORMS = 250000
MAX_EXAMPLES = 100
WINDOW = 20


def _tokens(data):
    return [word for line in data.decode("utf-8-sig").splitlines()
            if not SECTION.fullmatch(line.strip()) for word in _words(line)]


def _ratio(a, b):
    return a / b if b else None


def _distribution(counts):
    n = sum(counts.values())
    v = len(counts)
    h = (-math.fsum((c/n)*math.log2(c/n) for c in sorted(counts.values()))
         if n else None)
    hapax = sum(c == 1 for c in counts.values())
    return {"word_count": n, "distinct_word_forms": v,
            "type_token_ratio": _ratio(v, n),
            "hapax_form_count": hapax,
            "hapax_form_fraction": _ratio(hapax, v),
            "entropy_bits": h, "effective_vocabulary": 2**h if h is not None else None,
            "most_frequent_form_token_fraction": _ratio(max(counts.values(), default=0), n)}


def _moving_ttr(words):
    if len(words) < WINDOW:
        return {"window_count": 0, "mean_type_token_ratio": None}
    counts = Counter(words[:WINDOW])
    total = len(counts)
    for i in range(WINDOW, len(words)):
        old = words[i-WINDOW]
        counts[old] -= 1
        if not counts[old]:
            del counts[old]
        counts[words[i]] += 1
        total += len(counts)
    n = len(words)-WINDOW+1
    return {"window_count": n, "mean_type_token_ratio": total/(n*WINDOW)}


def corpus_lexicon(manifest, *, limit=20, include_words=False):
    if type(limit) is not int or not 1 <= limit <= MAX_EXAMPLES:
        raise ValueError("example limit must be an integer from 1 to 100")
    if type(include_words) is not bool:
        raise ValueError("include_words must be boolean")
    return _from_prepared(*_prepare(manifest), limit=limit, include_words=include_words)


def _from_prepared(catalog, objects, *, limit=20, include_words=False):
    aggregate = Counter()
    support = Counter()
    captured = []
    for digest, (data, expected_words) in sorted(objects.items()):
        words = _tokens(data)
        if len(words) != expected_words:
            raise ValueError("inconsistent token count")
        counts = Counter(words)
        aggregate.update(counts)
        if len(aggregate) > MAX_DISTINCT_FORMS:
            raise ValueError("distinct word form budget exceeded")
        support.update(counts.keys())
        captured.append((digest, counts, _moving_ttr(words)))
    records = []
    for digest, counts, moving in captured:
        exclusive = [w for w in counts if support[w] == 1]
        shared = len(counts)-len(exclusive)
        row = {"record_id": "lyrics:" + digest, **_distribution(counts),
               "moving_ttr": moving, "collection_exclusive_form_count": len(exclusive),
               "collection_shared_form_count": shared,
               "collection_exclusive_token_count": sum(counts[w] for w in exclusive),
               "collection_vocabulary_coverage": _ratio(len(counts), len(aggregate))}
        records.append(row)
    def examples(keys):
        rows = []
        for rank, word in enumerate(keys, 1):
            row = {"rank": rank, "token_count": aggregate[word],
                   "text_support_count": support[word],
                   "text_support_fraction": _ratio(support[word], len(records))}
            if include_words:
                row["normalized_word"] = word
            rows.append(row)
        return rows
    common = heapq.nsmallest(limit, aggregate,
                             key=lambda w: (-aggregate[w], -support[w], w))
    exclusive = heapq.nsmallest(limit, (w for w in aggregate if support[w] == 1),
                                key=lambda w: (-aggregate[w], w))
    exclusive_count = sum(n == 1 for n in support.values())
    moving_defined = [r["moving_ttr"]["mean_type_token_ratio"] for r in records
                      if r["moving_ttr"]["window_count"]]
    return {"schema": "klone.local_lyric_corpus_lexicon.v1",
            "source_manifest_sha256": catalog["manifest_sha256"],
            "source_inventory": catalog["inventory"],
            "method": {"unit": "unique_exact_utf8_text",
                       "normalization": "NFC_casefold_contiguous_written_letters",
                       "moving_ttr_window_tokens": WINDOW,
                       "moving_ttr_cross_line_within_text": True,
                       "moving_ttr_cross_text": False,
                       "include_words": include_words,
                       "max_distinct_forms": MAX_DISTINCT_FORMS,
                       "example_limit": limit},
            "summary": {**_distribution(aggregate),
                        "unique_text_count": len(records),
                        "collection_exclusive_form_count": exclusive_count,
                        "collection_shared_form_count": len(aggregate)-exclusive_count,
                        "moving_ttr_defined_text_count": len(moving_defined),
                        "moving_ttr_missing_text_count": len(records)-len(moving_defined),
                        "mean_of_text_moving_ttr": (
                            math.fsum(moving_defined)/len(moving_defined) if moving_defined else None),
                        "common_examples_omitted": len(aggregate)-len(common),
                        "exclusive_examples_omitted": exclusive_count-len(exclusive)},
            "records": records,
            "common_form_examples": examples(common),
            "exclusive_form_examples": examples(exclusive),
            "limitations": [
                "Written forms, not lemmas, meanings or verified language identification.",
                "Exclusive means observed in only one unique exact-byte text in this collection, not rare in Finnish.",
                "Distinct byte versions may share normalized content. Partial lyrics remain included as supplied.",
                "Moving TTR uses overlapping 20-token windows within each text; short texts are undefined, not zero.",
                "Corpus entropy and TTR are token-weighted and length-sensitive; mean moving TTR weights eligible texts equally.",
                "No quality score, author profiling, external corpus, network or automatic merging.",
                "Default omits word strings and release metadata. Content hashes are identifiers, not anonymization.",
            ]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--include-words", action="store_true")
    a = p.parse_args(argv)
    try:
        report = corpus_lexicon(a.manifest, limit=a.limit, include_words=a.include_words)
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Corpus lexicon failed: " + str(exc) + "\n")
    print(_json(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
