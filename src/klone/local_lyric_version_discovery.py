"""Discover written overlap candidates without inferring revision history."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations

from .local_lyric_archive_import import _prepare, _json
from .local_art_lyrics_study import _words, SECTION
from .local_lyric_similarity import _overlap, _trigrams

MAX_PAIRS = 125000
MAX_TOKEN_VISITS = 40000000
MAX_CANDIDATES = 20000
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
KINDS = ("same_normalized_lines", "same_normalized_word_sequence",
         "same_lines_reordered", "strict_line_containment",
         "high_word_coverage_with_trigrams", "high_word_jaccard_with_trigrams",
         "other_shared_lines_or_trigrams", "words_only", "no_shared_words")
SELECTED = KINDS[:6]


def _capture(data, expected):
    rows = [tuple(_words(line)) for line in data.decode("utf-8-sig").splitlines()
            if not SECTION.fullmatch(line.strip())]
    rows = [r for r in rows if r]
    tokens = tuple(w for row in rows for w in row)
    if len(tokens) != expected:
        raise ValueError("inconsistent word count")
    return rows, tokens, Counter(rows), Counter(tokens), _trigrams(rows)


def _classify(a, b, words, lines, phrases):
    ar, at, ac, _, _ = a
    br, bt, bc, _, _ = b
    if ar == br:
        return KINDS[0]
    if at == bt:
        return KINDS[1]
    if ac == bc:
        return KINDS[2]
    shared = lines["shared_count"]
    if shared >= 2 and shared == min(len(ar),len(br)) and len(ar) != len(br):
        return KINDS[3]
    if (phrases["shared_count"] >= 3
            and 5 * words["shared_count"] >= 4 * min(len(at),len(bt))):
        return KINDS[4]
    if (phrases["shared_count"] >= 1
            and 5 * words["shared_count"] >= 3 * words["union_count"]):
        return KINDS[5]
    if shared or phrases["shared_count"]:
        return KINDS[6]
    return KINDS[7] if words["shared_count"] else KINDS[8]


def _from_prepared(catalog, objects, *, include_metadata=False):
    ids = ["lyrics:"+d for d in sorted(objects)]
    n = len(ids)
    possible = n*(n-1)//2
    work = max(0,n-1)*sum(expected for _,expected in objects.values())
    if possible > MAX_PAIRS or work > MAX_TOKEN_VISITS:
        raise ValueError("exhaustive version comparison budget exceeded")
    captures = [_capture(*objects[d]) for d in sorted(objects)]
    refs = {rid:[] for rid in ids}
    releases = []
    for release in catalog["releases"]:
        rid = release["record_id"]
        row = {k:release[k] for k in ("selection_index","record_id","status")}
        if include_metadata:
            row.update({k:release[k] for k in ("title","source","release_id")})
        releases.append(row)
        if rid is not None:
            refs[rid].append(row["selection_index"])
    counts = Counter()
    degrees = Counter()
    candidates = []
    for i,j in combinations(range(n),2):
        a,b = captures[i],captures[j]
        words = _overlap(a[3],b[3])
        # No shared words implies no shared lines, trigrams or sequence.
        if not words["shared_count"]:
            counts["no_shared_words"] += 1
            continue
        lines = _overlap(a[2],b[2])
        phrases = _overlap(a[4],b[4])
        kind = _classify(a,b,words,lines,phrases)
        counts[kind] += 1
        if kind not in SELECTED:
            continue
        if len(candidates) >= MAX_CANDIDATES:
            raise ValueError("version candidate budget exceeded")
        pair = [ids[i],ids[j]]
        degrees.update(pair)
        containment = None
        if kind == "strict_line_containment":
            containment = pair if len(a[0]) < len(b[0]) else pair[::-1]
        candidates.append({"record_ids":pair,"kind":kind,
                           "contained_to_container":containment,
                           "overlap":{"words":words,"normalized_lines":lines,
                                      "within_line_trigrams":phrases}})
    if sum(counts.values()) != possible or sum(degrees.values()) != 2*len(candidates):
        raise ValueError("inconsistent version comparison accounting")
    # Components of the selected candidate graph, not equivalence classes.
    parent = {rid:rid for rid in ids}
    def find(rid):
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid
    for pair in candidates:
        a,b = sorted(find(x) for x in pair["record_ids"])
        parent[b] = a
    groups = {}
    for rid in ids:
        if degrees[rid]:
            groups.setdefault(find(rid),[]).append(rid)
    components = [{"record_ids":members,"record_count":len(members)}
                  for _,members in sorted(groups.items())]
    return {
        "schema":"klone.local_lyric_version_discovery.v1",
        "source_manifest_sha256":catalog["manifest_sha256"],
        "source_inventory":catalog["inventory"],
        "method":{"unit":"unique_exact_utf8_text","include_metadata":include_metadata,
                  "all_unique_pairs_compared":True,"max_pairs":MAX_PAIRS,
                  "max_token_visits":MAX_TOKEN_VISITS,"planned_token_visits":work,
                  "max_candidates":MAX_CANDIDATES,
                  "strict_containment_min_shared_lines":2,
                  "high_word_coverage_minimum":0.8,"coverage_min_shared_trigram_occurrences":3,
                  "high_word_jaccard_minimum":0.6,"jaccard_min_shared_trigram_occurrences":1,
                  "priority":list(KINDS),"line_order_lcs_computed":False},
        "summary":{"unique_text_count":n,"word_count":sum(len(c[1]) for c in captures),
                   "possible_pair_count":possible,"selected_pair_count":len(candidates),
                   "unselected_pair_count":possible-len(candidates),
                   "pair_kind_counts":{k:counts[k] for k in KINDS},
                   "connected_text_count":len(degrees),"isolated_text_count":n-len(degrees),
                   "component_count":len(components)},
        "records":[{"record_id":rid,"word_count":len(c[1]),"lyric_line_count":len(c[0]),
                    "release_selection_indices":refs[rid],"selected_degree":degrees[rid]}
                   for rid,c in zip(ids,captures)],
        "release_index":releases,"candidate_pairs":candidates,"components":components,
        "limitations":[
            "All unordered pairs of distinct exact-byte texts are compared when budgets permit. Exact duplicate releases share a text record.",
            "Thresholds are explicit exploratory selection rules, not calibrated version probabilities. Only selected pairs have detailed overlap reports.",
            "Coverage uses the smaller word occurrence count. Trigram support counts occurrences with multiplicity, not independent phrases.",
            "Normalization ignores punctuation, case, digits and recognized section headings; raw hashes preserve byte differences.",
            "Strict line containment is directional content inclusion, not chronology. Other pairs are unordered; no revision direction inferred.",
            "Candidate graph components are transitive and not equivalence classes or confirmed song families.",
            "No line-order LCS, semantic comparison, authorship inference, auto-merge or lyric reconstruction.",
            "Default omits release metadata and all lyric strings; metadata and hashes are not anonymization.",
            "All-pairs budget intentionally limits scale; larger selections need a separately specified indexed approach.",
            "No network, source mutation or persistent writes."]}


def version_discovery(manifest, *, include_metadata=False):
    if type(include_metadata) is not bool:
        raise ValueError("include_metadata must be boolean")
    return _from_prepared(*_prepare(manifest),include_metadata=include_metadata)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--include-metadata",action="store_true")
    a = p.parse_args(argv)
    try:
        report = version_discovery(a.manifest,include_metadata=a.include_metadata)
        raw = _json(report)
        if len(raw.encode("utf-8")) > MAX_OUTPUT_BYTES:
            raise ValueError("version report output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Version discovery failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
