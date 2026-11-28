"""Find exact written lyric relationships in explicitly selected local files."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from .local_lyric_similarity import _capture, _compare_captures, _trigrams, MAX_LCS_CELLS

MAX_SELECTIONS = 2500
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_TOTAL_TOKENS = 1000000
MAX_POSTING_PAIR_VISITS = 2000000
MAX_CANDIDATES = 20000
MAX_TOTAL_LCS_CELLS = 8000000
MAX_PAIR_TOKEN_VISITS = 8000000


def _choose2(n):
    return n*(n-1)//2


def build_index(paths):
    paths=list(paths)
    if not 1 <= len(paths) <= MAX_SELECTIONS:
        raise ValueError("expected 1 to 2500 lyric selections")
    by_path={}
    by_digest={}
    selections=[]
    total_bytes=total_tokens=0
    for path in paths:
        key=Path(path)
        if key not in by_path:
            capture=_capture(key)
            source,rows,tokens=capture
            total_bytes+=source["byte_count"]
            total_tokens+=len(tokens)
            if total_bytes>MAX_TOTAL_BYTES or total_tokens>MAX_TOTAL_TOKENS:
                raise ValueError("collection capture budget exceeded")
            digest=source["sha256"]
            if digest in by_digest and by_digest[digest]!=capture:
                raise ValueError("inconsistent captured source")
            by_digest.setdefault(digest,capture)
            by_path[key]=digest
        selections.append({"selection_index":len(selections)+1,
                           "record_id":"lyrics:"+by_path[key]})
    captures=[by_digest[d] for d in sorted(by_digest)]
    ids=["lyrics:"+c[0]["sha256"] for c in captures]
    # Exact tuple keys remain in memory only. No text or per-phrase hashes in output.
    postings={k:defaultdict(list) for k in ("normalized_lines","within_line_trigrams","normalized_word_sequence")}
    nonempty=0
    for i,(_,rows,tokens) in enumerate(captures):
        if not tokens:
            continue
        nonempty+=1
        for row in set(rows):
            postings["normalized_lines"][row].append(i)
        for tri in _trigrams(rows):
            postings["within_line_trigrams"][tri].append(i)
        postings["normalized_word_sequence"][tuple(tokens)].append(i)
    visits=sum(_choose2(len(p)) for table in postings.values() for p in table.values())
    if visits>MAX_POSTING_PAIR_VISITS:
        raise ValueError("posting pair visit budget exceeded")
    candidate={}
    # Bit flags retain why each candidate was selected, independently of relation priority.
    for bit,table in enumerate(postings.values()):
        for p in table.values():
            for pair in combinations(p,2):
                candidate[pair]=candidate.get(pair,0)|(1<<bit)
                if len(candidate)>MAX_CANDIDATES:
                    raise ValueError("candidate pair budget exceeded")
    pair_token_visits=sum(len(captures[i][2])+len(captures[j][2]) for i,j in candidate)
    if pair_token_visits>MAX_PAIR_TOKEN_VISITS:
        raise ValueError("candidate token work budget exceeded")
    cells=sum(cost for i,j in candidate
              if (cost:=len(captures[i][1])*len(captures[j][1]))<=MAX_LCS_CELLS)
    if cells>MAX_TOTAL_LCS_CELLS:
        raise ValueError("candidate LCS work budget exceeded")
    pairs=[]
    counts=Counter()
    for (i,j),mask in sorted(candidate.items()):
        r=_compare_captures(captures[i],captures[j])
        counts[r["relation"]]+=1
        pairs.append({"record_ids":[ids[i],ids[j]],
                      "candidate_reasons":[k for bit,k in enumerate(postings) if mask&(1<<bit)],
                      "relation":r["relation"],"overlap":r["overlap"],
                      "line_order":r["line_order"]})
    n=len(ids)
    insufficient=_choose2(n)-_choose2(nonempty)
    no_match=_choose2(nonempty)-len(pairs)
    return {
        "schema":"klone.local_lyric_inverted_index.v1",
        "inventory":{"selection_count":len(selections),"unique_record_count":n,
                     "duplicate_selection_count":len(selections)-n,
                     "nonempty_record_count":nonempty,
                     "possible_pair_count":_choose2(n),
                     "candidate_pair_count":len(pairs),
                     "noncandidate_nonempty_pair_count":no_match,
                     "insufficient_content_pair_count":insufficient},
        "records":[{"record_id":i,"source":c[0]} for i,c in zip(ids,captures)],
        "selections":selections,
        "candidate_relation_counts":dict(sorted(counts.items())),
        "index_statistics":{k:{"distinct_keys":len(table),
                               "posting_entries":sum(map(len,table.values())),
                               "pair_visits":sum(_choose2(len(p)) for p in table.values())}
                            for k,table in postings.items()},
        "candidate_pairs":pairs,
        "method":{"normalization":"V14.2 exact written normalization",
                  "candidate_rule":"shared_normalized_line_or_within_line_trigram_or_identical_nonempty_word_sequence",
                  "max_selections":MAX_SELECTIONS,"max_total_bytes":MAX_TOTAL_BYTES,
                  "max_total_tokens":MAX_TOTAL_TOKENS,
                  "max_posting_pair_visits":MAX_POSTING_PAIR_VISITS,
                  "max_candidates":MAX_CANDIDATES,"max_total_lcs_cells":MAX_TOTAL_LCS_CELLS,
                  "max_pair_token_visits":MAX_PAIR_TOKEN_VISITS,"planned_pair_token_visits":pair_token_visits,
                  "captured_bytes":total_bytes,"captured_tokens":total_tokens,
                  "posting_pair_visits":visits,"planned_lcs_cells":cells},
        "limitations":[
            "Exhaustive for the specified exact candidate rule when budgets permit; not exhaustive for shared individual words, semantic similarity or phonetic similarity.",
            "Noncandidate nonempty pairs have no shared normalized lines or within-line trigrams and no identical word sequence; word overlap may still exist.",
            "Empty texts are excluded from candidates and accounted for separately. Byte-identical sources are deduplicated, not deleted.",
            "Budgets reject the entire study rather than silently dropping candidates; common lines can exhaust the budget.",
            "LCS can be individually unavailable under the existing per-pair cell limit.",
            "No inferred version direction, authorship or automatic merging. No raw text, paths, phrase hashes, network or persistent writes.",
            "Explicit lexical paths are captured once; collection capture is not an atomic filesystem snapshot.",
        ],
    }


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("lyrics",nargs="+")
    args=p.parse_args(argv)
    try:
        report=build_index(args.lyrics)
    except (OSError,ValueError) as exc:
        p.exit(2,"Lyric index failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
