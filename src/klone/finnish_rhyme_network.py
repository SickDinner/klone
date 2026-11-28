"""Bounded local poetry occurrence networks, not verified phonetic rhymes."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from .finnish_poetry_patterns import _analyze_poetry

KINDS = ("one_nucleus","two_nuclei","three_or_more_nuclei")
SCOPES = ("within_line","line_end")


def rhyme_network(path):
    # Stream all candidate edges into a disjoint-set forest. Only the original
    # bounded example list is exported, not the potentially quadratic edge list.
    parent = {}
    size = {}
    edges = {}
    flagged = {}

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def add(event):
        a,b = map(tuple,event["positions"])
        for node in (a,b):
            if node not in parent:
                parent[node] = node
                size[node] = 1
                edges[node] = Counter()
                flagged[node] = 0
        x,y = find(a),find(b)
        if x != y:
            if size[x] < size[y]:
                x,y = y,x
            parent[y] = x
            size[x] += size.pop(y)
            edges[x].update(edges.pop(y))
            flagged[x] += flagged.pop(y)
        edges[x][(event["scope"],event["kind"])] += 1
        flagged[x] += int(event["either_word_flagged"])

    poetry = _analyze_poetry(path,on_candidate=add)
    members = defaultdict(list)
    for node in sorted(parent):
        members[find(node)].append(list(node))

    components = []
    for root,nodes in sorted(members.items(),key=lambda item:item[1][0]):
        count = sum(edges[root].values())
        n = len(nodes)
        components.append({
            "component_id":len(components)+1,
            "positions":nodes,
            "node_count":n,
            "edge_count":count,
            "edge_density":2*count/(n*(n-1)),
            "edges_by_scope":{s:sum(edges[root][s,k] for k in KINDS) for s in SCOPES},
            "edges_by_kind":{k:sum(edges[root][s,k] for s in SCOPES) for k in KINDS},
            "flagged_edge_count":flagged[root],
        })

    total = poetry["structure"]["word_tokens"]
    edge_count = sum(c["edge_count"] for c in components)
    return {
        "schema":"klone.finnish_rhyme_network.v1",
        "source":poetry["source"],
        "inventory":{
            "word_occurrence_count":total,
            "connected_occurrence_count":len(parent),
            "occurrences_without_candidate_edge":total-len(parent),
            "candidate_edge_count":edge_count,
            "nontrivial_component_count":len(components),
            "largest_component_node_count":max((c["node_count"] for c in components),default=0),
            "connected_occurrence_fraction":len(parent)/total if total else None,
        },
        "pair_accounting":{
            "within_line":poetry["within_line_pairs"],
            "line_end":poetry["line_end_pairs"],
        },
        "components":components,
        "edge_examples":poetry["candidate_examples"],
        "edge_examples_truncated":poetry["candidate_examples_truncated"],
        "edge_example_limit":poetry["candidate_example_limit"],
        "limitations":[
            "Nodes are word occurrences identified by source line and one-based token index, not unique word forms.",
            "Edges reuse V12.3 written suffix candidates, excluding identical forms and unsupported pairs.",
            "Within-line pairs and line-end pairs at most three lyric lines apart within a stanza only.",
            "Connected components are transitive; membership does not imply every member rhymes with every other member.",
            "Density is computed over all possible unordered pairs within a component, including pairs outside the candidate search scope.",
            "Occurrences without edges include unsupported tokens and supported tokens without a matching candidate.",
            "All candidate edges contribute to component counts; only a bounded list of example edges is exported.",
            "Written syllable estimates are not verified pronunciation; no quality ranking, raw words, paths, network access or persistent writes.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lyrics",type=Path)
    args = parser.parse_args(argv)
    try:
        report = rhyme_network(args.lyrics)
    except (OSError,ValueError) as exc:
        parser.exit(2,"Rhyme network failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
