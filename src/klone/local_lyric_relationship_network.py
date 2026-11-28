"""Build a descriptive relationship network for explicitly selected local lyrics."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json

from .local_lyric_inverted_index import build_index


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,
                                    separators=(",",":"),allow_nan=False).encode()).hexdigest()


class _Partition:
    def __init__(self,ids):
        self.parent={i:i for i in ids}

    def root(self,i):
        while self.parent[i]!=i:
            self.parent[i]=self.parent[self.parent[i]]
            i=self.parent[i]
        return i

    def join(self,a,b):
        a,b=sorted((self.root(a),self.root(b)))
        self.parent[b]=a

    def groups(self):
        result=defaultdict(list)
        for i in sorted(self.parent):
            result[self.root(i)].append(i)
        return [result[k] for k in sorted(result)]


def _classify(pair):
    a,b=pair["record_ids"]
    relation=pair["relation"]
    lines=pair["overlap"]["normalized_lines"]
    if relation in ("identical_normalized_lines","identical_normalized_word_sequence"):
        return "same_written_word_sequence",None
    if relation=="same_normalized_lines_reordered":
        return "same_lines_reordered",None
    if relation=="shared_normalized_lines":
        shared=lines["shared_count"]
        first,second=lines["first_count"],lines["second_count"]
        if 0<shared==first<second:
            return "strict_line_multiset_containment",[a,b]
        if 0<shared==second<first:
            return "strict_line_multiset_containment",[b,a]
        return "partial_line_overlap",None
    if relation=="shared_within_line_trigrams":
        return "phrase_overlap_only",None
    raise ValueError("unexpected candidate relation")


def relationship_network(paths):
    index=build_index(paths)
    records=index["records"]
    ids=[r["record_id"] for r in records]
    nonempty=[r["record_id"] for r in records if r["source"]["word_count"]]
    empty=[r["record_id"] for r in records if not r["source"]["word_count"]]
    all_links=_Partition(nonempty)
    sequence=_Partition(nonempty)
    line_multiset=_Partition(nonempty)
    degrees=Counter()
    edges=[]
    counts=Counter()
    for p in index["candidate_pairs"]:
        a,b=p["record_ids"]
        kind,containment=_classify(p)
        counts[kind]+=1
        degrees.update((a,b))
        all_links.join(a,b)
        if kind=="same_written_word_sequence":
            sequence.join(a,b)
        lines=p["overlap"]["normalized_lines"]
        if 0<lines["shared_count"]==lines["first_count"]==lines["second_count"]:
            line_multiset.join(a,b)
        edges.append({"record_ids":[a,b],"kind":kind,
                      "source_relation":p["relation"],
                      "contained_to_container":containment,
                      "candidate_reasons":p["candidate_reasons"],
                      "overlap":p["overlap"],"line_order":p["line_order"]})
    component_counts=Counter()
    for e in edges:
        component_counts[all_links.root(e["record_ids"][0])]+=1
    components=[]
    isolates=[]
    for group in all_links.groups():
        n=len(group)
        if n==1:
            isolates.extend(group)
            continue
        possible=n*(n-1)//2
        direct=component_counts[all_links.root(group[0])]
        components.append({"record_ids":group,"record_count":n,
                           "direct_edge_count":direct,"possible_pair_count":possible,
                           "nonedge_pair_count":possible-direct,
                           "direct_edge_fraction":direct/possible,
                           "all_pairs_directly_linked":direct==possible})
    seq_groups=[g for g in sequence.groups() if len(g)>1]
    line_groups=[g for g in line_multiset.groups() if len(g)>1]
    return {
        "schema":"klone.local_lyric_relationship_network.v1",
        "source_index_sha256":_digest(index),
        "source_index_inventory":index["inventory"],
        "source_index_method":index["method"],
        "records":[dict(r,candidate_degree=degrees[r["record_id"]]) for r in records],
        "selections":index["selections"],
        "edges":edges,
        "components":components,
        "isolated_nonempty_record_ids":isolates,
        "empty_record_ids":empty,
        "equivalence_groups":{"normalized_word_sequence":seq_groups,
                              "normalized_line_multiset":line_groups},
        "summary":{"record_count":len(ids),"direct_edge_count":len(edges),
                   "edge_kind_counts":dict(sorted(counts.items())),
                   "connected_component_count":len(components),
                   "connected_record_count":sum(c["record_count"] for c in components),
                   "isolated_nonempty_count":len(isolates),"empty_record_count":len(empty),
                   "within_component_nonedge_pair_count":sum(c["nonedge_pair_count"] for c in components),
                   "word_sequence_group_count":len(seq_groups),
                   "line_multiset_group_count":len(line_groups)},
        "method":{"edge_scope":"all_V14.4_exact_candidates",
                  "component_scope":"undirected_candidate_connectivity_excluding_empty",
                  "containment_direction":"strict_normalized_line_multiset_subset_to_superset",
                  "chronological_direction_inferred":False,
                  "automatic_merge":False},
        "limitations":index["limitations"]+[
            "Connected components are not equivalence classes or inferred song families; indirect links are not direct evidence.",
            "Word sequence and line multiset equivalence are separate exact written relations; normalization loses punctuation, headings and case.",
            "Containment ignores line order and refers to occurrences; it does not establish revision, derivation or chronology.",
            "All candidate links, including short common phrases, contribute to connectivity. No calibrated similarity threshold or semantic inference.",
            "Empty and isolated nonempty records are separate; no direct link does not establish unrelated meaning.",
            "Source index digest is canonical JSON provenance, not an authenticated signature.",
        ],
    }


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("lyrics",nargs="+")
    a=p.parse_args(argv)
    try:
        r=relationship_network(a.lyrics)
    except (OSError,ValueError) as exc:
        p.exit(2,"Lyric network failed: "+str(exc)+"\n")
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
