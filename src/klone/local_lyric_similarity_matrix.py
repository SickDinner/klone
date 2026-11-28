"""Local lyric collection comparison; no inferred authorship or automatic deletion."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from .local_lyric_similarity import _capture, _compare_captures, MAX_LCS_CELLS

MAX_SELECTIONS = 48
MAX_COLLECTION_TOKENS = 131072
MAX_COLLECTION_LCS_CELLS = 8000000
METRICS = ("words", "normalized_lines", "within_line_trigrams")


def similarity_matrix(paths):
    paths = list(paths)
    if not 1 <= len(paths) <= MAX_SELECTIONS:
        raise ValueError("expected 1 to 48 lyric selections")
    by_path = {}
    by_digest = {}
    selections = []
    tokens = 0
    for path in paths:
        key = Path(path)
        if key not in by_path:
            capture = _capture(key)
            tokens += len(capture[2])
            if tokens > MAX_COLLECTION_TOKENS:
                raise ValueError("collection token limit exceeded")
            digest = capture[0]["sha256"]
            if digest in by_digest and by_digest[digest] != capture:
                raise ValueError("inconsistent captured source")
            by_digest.setdefault(digest, capture)
            by_path[key] = digest
        digest = by_path[key]
        selections.append({"selection_index":len(selections)+1,
                           "record_id":"lyrics:"+digest})
    captures = [by_digest[k] for k in sorted(by_digest)]
    records = [{"record_id":"lyrics:"+c[0]["sha256"],"source":c[0]}
               for c in captures]
    ids = [r["record_id"] for r in records]
    n = len(captures)
    # Count only pairs for which the standalone LCS would run.
    cells = sum(cost for a,b in combinations(captures,2)
                if (cost := len(a[1])*len(b[1])) <= MAX_LCS_CELLS)
    # Diagonals can be computed directly without dynamic programming.
    if cells > MAX_COLLECTION_LCS_CELLS:
        raise ValueError("collection LCS work limit exceeded")
    names = [k+"_jaccard" for k in METRICS]
    names += [k+"_coverage" for k in METRICS]
    names += ["line_order_coverage"]
    matrices = {k:[[None]*n for _ in range(n)] for k in names}
    for i,c in enumerate(captures):
        for k,count in zip(METRICS,(len(c[2]),len(c[1]),
                                  sum(max(0,len(row)-2) for row in c[1]))):
            for suffix in ("_jaccard","_coverage"):
                matrices[k+suffix][i][i] = 1.0 if count else None
        # Preserve the standalone LCS cell-limit semantics even on diagonal.
        if c[1] and len(c[1])**2 <= MAX_LCS_CELLS:
            matrices["line_order_coverage"][i][i] = 1.0
    pairs = []
    relations = Counter()
    for i,j in combinations(range(n),2):
        report = _compare_captures(captures[i],captures[j])
        relations[report["relation"]] += 1
        pairs.append({"record_ids":[ids[i],ids[j]],"report":report})
        for k,m in report["overlap"].items():
            matrix = matrices[k+"_jaccard"]
            matrix[i][j] = matrix[j][i] = m["multiset_jaccard"]
            matrix = matrices[k+"_coverage"]
            matrix[i][j],matrix[j][i] = m["first_coverage"],m["second_coverage"]
        m = report["line_order"]
        matrices["line_order_coverage"][i][j] = m["first_coverage"]
        matrices["line_order_coverage"][j][i] = m["second_coverage"]
    return {
        "schema":"klone.local_lyric_similarity_matrix.v1",
        "inventory":{"selection_count":len(selections),"unique_record_count":n,
                     "duplicate_selection_count":len(selections)-n,
                     "pair_count":len(pairs),"relation_counts":dict(sorted(relations.items()))},
        "records":records,"selections":selections,"matrix_record_ids":ids,
        "matrices":matrices,"pairs":pairs,
        "method":{"max_selections":MAX_SELECTIONS,
                  "max_collection_tokens":MAX_COLLECTION_TOKENS,
                  "max_collection_lcs_cells":MAX_COLLECTION_LCS_CELLS,
                  "planned_off_diagonal_lcs_cells":cells,
                  "matrix_order":"source_sha256_ascending",
                  "coverage_direction":"row_covered_by_column",
                  "deduplication":"exact_source_sha256"},
        "limitations":[
            "Exact written overlap, not semantic equivalence or authorship.",
            "No inferred version direction, duplicate threshold or automatic merging.",
            "Null is undefined or LCS cell-limited; zero is measured absence of overlap.",
            "Each distinct lexical Path is captured once; duplicate selections reuse it. Different paths can alias the same source. Not an atomic filesystem snapshot.",
            "Collection token limit counts distinct selected paths, including byte-identical aliases; aggregate LCS limit rejects excessive work before comparisons.",
            "Output preserves every distinct source and original selection order, without raw lyrics or paths. No network or persistent writes.",
        ],
    }


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("lyrics",nargs="+")
    args=p.parse_args(argv)
    try:
        report=similarity_matrix(args.lyrics)
    except (OSError,ValueError) as exc:
        p.exit(2,"Lyric matrix failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
