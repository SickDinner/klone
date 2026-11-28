"""Descriptive within-line written-form cooccurrence; no semantic inference."""
from __future__ import annotations

import argparse
from collections import Counter
import heapq
import math

from .local_art_lyrics_study import SECTION, _words
from .local_lyric_archive_import import _prepare, _json

MAX_WINDOW = 5
MAX_DISTINCT_PAIRS = 250000
MAX_VISITS = 5000000
MAX_EXAMPLES = 100


def _local(data, window, remaining):
    counts = Counter()
    distances = Counter()
    histogram = Counter()
    visits = self_pairs = tokens = 0
    for line in data.decode("utf-8-sig").splitlines():
        if SECTION.fullmatch(line.strip()):
            continue
        words = _words(line)
        tokens += len(words)
        for i,a in enumerate(words):
            for d in range(1,min(window,len(words)-i-1)+1):
                visits += 1
                if visits > remaining:
                    raise ValueError("cooccurrence visit budget exceeded")
                b = words[i+d]
                if a == b:
                    self_pairs += 1
                    continue
                key = tuple(sorted((a,b)))
                counts[key] += 1
                distances[key] += d
                histogram[d] += 1
                if len(counts)>MAX_DISTINCT_PAIRS:
                    raise ValueError("distinct pair budget exceeded")
    return counts, distances, histogram, visits, self_pairs, tokens


def _from_prepared(catalog, objects, *, window, min_count, limit, include_words):
    counts, distances, support, endpoints, histogram = (Counter() for _ in range(5))
    visits = excluded = tokens = 0
    records = []
    for digest,(data,expected) in sorted(objects.items()):
        local, ds, hist, v, same, n = _local(data,window,MAX_VISITS-visits)
        if n != expected:
            raise ValueError("inconsistent local token count")
        visits += v
        excluded += same
        tokens += n
        counts.update(local)
        if len(counts)>MAX_DISTINCT_PAIRS:
            raise ValueError("distinct pair budget exceeded")
        distances.update(ds)
        support.update(local.keys())
        histogram.update(hist)
        records.append({"record_id":"lyrics:"+digest,"word_count":n,
                        "position_pair_visits":v,"excluded_same_form_pairs":same,
                        "distinct_form_pair_occurrences":v-same,
                        "distinct_pair_types":len(local),
                        "repeated_pair_type_count":sum(c>1 for c in local.values())})
    total = sum(counts.values())
    if tokens != catalog["inventory"]["unique_word_tokens"] or total != visits-excluded:
        raise ValueError("inconsistent corpus accounting")
    for (a,b),c in counts.items():
        endpoints[a] += c
        endpoints[b] += c

    def pmi(key):
        a,b = key
        return math.log2(2*total*counts[key]/(endpoints[a]*endpoints[b]))

    def example(key,rank):
        a,b = key
        c = counts[key]
        row = {"rank":rank,"pair_occurrences":c,"text_support_count":support[key],
               "first_endpoint_count":endpoints[a],"second_endpoint_count":endpoints[b],
               "mean_position_distance":distances[key]/c,"pmi_bits":pmi(key)}
        if include_words:
            row["normalized_words"] = [a,b]
        return row

    eligible = sum(c>=min_count for c in counts.values())
    frequent = heapq.nsmallest(limit,(k for k in counts if counts[k]>=min_count),
                               key=lambda k:(-counts[k],-support[k],k))
    associated = heapq.nsmallest(limit,(k for k in counts if counts[k]>=min_count),
                                 key=lambda k:(-pmi(k),-counts[k],-support[k],k))
    return {"schema":"klone.local_lyric_cooccurrence.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_inventory":catalog["inventory"],
            "method":{"unit":"unique_exact_utf8_text","normalization":"V14.9 written forms",
                      "window_positions":window,"cross_line":False,"unordered_pairs":True,
                      "same_form_pairs_excluded":True,"minimum_example_count":min_count,
                      "example_limit_per_ranking":limit,"include_words":include_words,
                      "pmi":"log2(2*N*c/(endpoint_a*endpoint_b)) over symmetrized distinct-form pair events",
                      "max_distinct_pairs":MAX_DISTINCT_PAIRS,"max_position_pair_visits":MAX_VISITS},
            "summary":{"unique_text_count":len(records),"word_count":tokens,
                       "position_pair_visits":visits,"excluded_same_form_pairs":excluded,
                       "distinct_form_pair_occurrences":total,"distinct_pair_types":len(counts),
                       "cross_text_pair_type_count":sum(n>1 for n in support.values()),
                       "endpoint_total":sum(endpoints.values()),
                       "distance_histogram":{str(d):histogram[d] for d in range(1,window+1)},
                       "eligible_example_pair_types":eligible,
                       "below_minimum_pair_types":len(counts)-eligible,
                       "frequency_examples_omitted":eligible-len(frequent),
                       "pmi_examples_omitted":eligible-len(associated)},
            "records":records,
            "frequency_examples":[example(k,i) for i,k in enumerate(frequent,1)],
            "pmi_examples":[example(k,i) for i,k in enumerate(associated,1)],
            "limitations":[
                "Only within-line written token positions; punctuation does not itself create a boundary.",
                "Same-form position pairs are counted separately and excluded from the association sample.",
                "PMI uses a random orientation of each retained unordered event and endpoint marginals from that same sample.",
                "Frequency threshold restricts displayed examples only; all retained events contribute to marginals.",
                "PMI may favor rare pairs; descriptive association is not statistical significance, causality or semantic similarity.",
                "Exact-byte duplicates count once; partial texts remain as supplied.",
                "Default omits word strings and release metadata; hashes are not anonymization.",
                "No network, source writes or automatic merging."]}


def cooccurrence_study(manifest, *, window=3, min_count=2, limit=20, include_words=False):
    if type(window) is not int or not 1<=window<=MAX_WINDOW:
        raise ValueError("window must be an integer from 1 to 5")
    if type(min_count) is not int or not 1<=min_count<=MAX_VISITS:
        raise ValueError("invalid minimum example count")
    if type(limit) is not int or not 1<=limit<=MAX_EXAMPLES or type(include_words) is not bool:
        raise ValueError("invalid example limit or term disclosure")
    return _from_prepared(*_prepare(manifest),window=window,min_count=min_count,
                          limit=limit,include_words=include_words)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--window",type=int,default=3)
    p.add_argument("--min-count",type=int,default=2)
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--include-words",action="store_true")
    a = p.parse_args(argv)
    try:
        report = cooccurrence_study(a.manifest,window=a.window,min_count=a.min_count,
                                   limit=a.limit,include_words=a.include_words)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Lyric cooccurrence failed: "+str(exc)+"\n")
    print(_json(report),end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
