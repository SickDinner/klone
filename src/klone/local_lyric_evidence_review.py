"""Descriptive evidence review for local lyric research, not scientific certification."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import math
import statistics

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_style_study import _study as _style, METRICS
from .local_lyric_written_rhythm import _from_prepared as _rhythm
from .local_literary_observatory import _digest

MAX_OMISSION_VISITS = 20000000
MAX_OUTPUT_BYTES = 8 * 1024 * 1024


def _correlation(pairs):
    if len(pairs)<3:
        return None
    x,y=zip(*pairs)
    if min(x)==max(x) or min(y)==max(y):
        return None
    return statistics.correlation(x,y)


def _pairs(groups,a,b):
    out=[]
    members=0
    for g in groups:
        both=[(v[a],v[b]) for v in g if v[a] is not None and v[b] is not None]
        if both:
            x,y=zip(*both)
            out.append((statistics.mean(x),statistics.mean(y)))
            members+=len(both)
    return out,members


def _same(a,b):
    return (a is None and b is None) or (
        a is not None and b is not None and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10))


def _direction(r):
    return None if r is None else ("positive" if r>1e-10 else "negative" if r< -1e-10 else "near_zero")


def _omissions(pairs):
    values=[_correlation(pairs[:i]+pairs[i+1:]) for i in range(len(pairs))]
    valid=[v for v in values if v is not None]
    return {"experiment_count":len(values),"defined_count":len(valid),
            "undefined_count":len(values)-len(valid),
            "minimum":min(valid) if valid else None,"maximum":max(valid) if valid else None,
            "direction_counts":{k:sum(_direction(v)==k for v in valid)
                                for k in ("negative","near_zero","positive")}}


def _assessment(a,b,omissions,n):
    da,db=_direction(a),_direction(b)
    if a is None or b is None or not omissions["defined_count"]:
        return "insufficient_defined_evidence"
    if n<20 or omissions["undefined_count"]:
        return "limited_support"
    if da!=db or omissions["direction_counts"].get(db,0)!=omissions["defined_count"]:
        return "direction_sensitive"
    if abs(a-b)>.1:
        return "weighting_sensitive"
    if min(abs(a),abs(b))<.2:
        return "small_descriptive_association"
    return "direction_consistent_in_tested_scenarios"


def _review(catalog,objects,*,analyze=None,version=None):
    style=_style(catalog,objects,analyze=analyze,version=version)
    rhythm=_rhythm(catalog,objects)
    ids=["lyrics:"+d for d in sorted(objects)]
    for r in (style,rhythm):
        if (r["source_manifest_sha256"]!=catalog["manifest_sha256"]
                or r["source_inventory"]!=catalog["inventory"]
                or [x["record_id"] for x in r["records"]]!=ids):
            raise ValueError("inconsistent literary evidence source")
    grouped={}
    for s,r in zip(style["records"],rhythm["records"]):
        if s["metrics"]["word_count"]!=r["word_count"]:
            raise ValueError("inconsistent literary evidence word count")
        grouped.setdefault(s["group_id"],[]).append(s["metrics"])
    single=[[r["metrics"]] for r in style["records"]]
    groups=list(grouped.values())
    expected_groups={g["group_id"]:g["text_count"] for g in style["groups"]}
    if expected_groups!={k:len(v) for k,v in grouped.items()}:
        raise ValueError("inconsistent literary group membership")
    a_rows=style["scenarios"]["equal_text"]["correlations"]
    b_rows=style["scenarios"]["equal_candidate_group"]["correlations"]
    keys=list(combinations(METRICS,2))
    if len(a_rows)!=len(keys) or len(b_rows)!=len(keys):
        raise ValueError("inconsistent correlation inventory")
    work=0
    results=[]
    for (a,b),left,right in zip(keys,a_rows,b_rows):
        p,na=_pairs(single,a,b)
        q,nb=_pairs(groups,a,b)
        ra,rb=_correlation(p),_correlation(q)
        for row,value,pairs,members in ((left,ra,p,na),(right,rb,q,nb)):
            if (row["metrics"]!=[a,b] or row["defined_unit_count"]!=len(pairs)
                    or row["contributing_text_count"]!=members
                    or not _same(row["pearson_r"],value)):
                raise ValueError("independent literary correlation mismatch")
        work+=len(q)*max(0,len(q)-1)
        if work>MAX_OMISSION_VISITS:
            raise ValueError("literary omission budget exceeded")
        omission=_omissions(q)
        results.append({"metrics":[a,b],"equal_text_r":ra,"equal_group_r":rb,
                        "text_support_count":len(p),"group_support_count":len(q),
                        "group_contributing_text_count":nb,
                        "group_minus_text_r":rb-ra if ra is not None and rb is not None else None,
                        "leave_one_defined_group_out":omission,
                        "assessment":_assessment(ra,rb,omission,len(q))})
    s=rhythm["summary"]
    p=s["primary_complete_line_distribution"]
    a=s["alternate_complete_line_distribution"]
    pt=s["primary_transitions"]
    at=s["alternate_transitions"]
    if p["count"]!=a["count"] or pt["eligible_pair_count"]!=at["eligible_pair_count"]:
        raise ValueError("inconsistent rhythm sensitivity denominator")
    def change(x,y):
        return {"primary":x,"alternate":y,"delta":y-x if x is not None and y is not None else None}
    rhythm_comparison={
        "estimated_word_count":s["estimated_word_count"],"word_count":s["word_count"],
        "flagged_word_count":s["flagged_word_count"],
        "complete_line_count":s["complete_line_count"],"lyric_line_count":s["lyric_line_count"],
        "eligible_transition_count":pt["eligible_pair_count"],
        "adjacent_transition_count":pt["adjacent_pair_count"],
        "changed_complete_line_count":s["complete_line_alternate_changed_count"],
        "estimated_syllables":change(s["primary_syllables_in_estimated_words"],
                                     s["alternate_syllables_in_estimated_words"]),
        "complete_line_mean":change(p["mean"],a["mean"]),
        "complete_line_median":change(p["median"],a["median"]),
        "equal_transition_fraction":change(pt["equal_fraction"],at["equal_fraction"]),
        "mean_absolute_transition_change":change(pt["mean_absolute_change"],at["mean_absolute_change"])}
    inv=catalog["inventory"]
    return {"schema":"klone.local_lyric_evidence_review.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],"source_inventory":inv,
            "source_report_digests":{"style":_digest(style),"rhythm":_digest(rhythm)},
            "method":{"native":analyze is not None,"min_group_support":20,
                      "small_association_threshold":.2,"weighting_delta_threshold":.1,
                      "near_zero_tolerance":1e-10,"max_omission_visits":MAX_OMISSION_VISITS,
                      "omission_unit":"one pairwise-defined candidate group at a time"},
            "summary":{"unique_text_count":len(ids),"word_count":inv["unique_word_tokens"],
                       "group_count":len(groups),"correlation_count":len(results),
                       "omission_experiment_count":sum(r["leave_one_defined_group_out"]["experiment_count"] for r in results),
                       "omission_pair_visits":work,
                       "assessment_counts":dict(sorted(Counter(r["assessment"] for r in results).items()))},
            "correlations":results,"rhythm_sensitivity":rhythm_comparison,
            "unresolved_questions":[
                "Completeness of supplied partial lyrics and representativeness of the archive.",
                "Pronunciation, sung timing, beat alignment and audio-based rhyme accuracy.",
                "Contextual lemma accuracy, language mix and comparative author benchmarks.",
                "Causality, artistic quality and statistical population generalization."],
            "limitations":[
                "Recomputed source reports and independent arithmetic agreement are not independent scientific validation.",
                "Thresholds are descriptive review heuristics, not significance tests or confidence levels.",
                "Omissions hold candidate groups and original metrics fixed; they do not rebuild the corpus or groups.",
                "No imputation; omissions concern only groups with both metrics defined.",
                "Primary and alternate rhythm estimates share the same rule family; their agreement cannot validate pronunciation.",
                "No raw lyric terms or metadata, no external access or source mutation."]}


def evidence_review(manifest,*,native=False):
    if type(native) is not bool:
        raise ValueError("native must be boolean")
    prepared=_prepare(manifest)
    if not native:
        return _review(*prepared)
    try:
        from libvoikko import Voikko,VoikkoException
    except ImportError as exc:
        raise ValueError("optional libvoikko unavailable; no fallback used") from exc
    try:
        version=Voikko.getVersion()
        if not isinstance(version,str) or not version or len(version)>128:
            raise ValueError("invalid backend version")
        engine=Voikko("fi")
        try:
            return _review(*prepared,analyze=engine.analyze,version=version)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("native analysis failed; no fallback used") from exc


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--native",action="store_true")
    a=p.parse_args(argv)
    try:
        raw=_json(evidence_review(a.manifest,native=a.native))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("literary evidence output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Literary evidence review failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
