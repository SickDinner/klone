"""Local descriptive lyric style study with explicit version-family sensitivity."""
from __future__ import annotations

import argparse
import math
from itertools import combinations
from statistics import quantiles, median

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_research_profiles import _assemble
from .local_lyric_word_relations import _from_prepared as _relations, RHYME
from .local_lyric_version_discovery import _from_prepared as _versions
from .local_literary_observatory import _digest

MAX_OUTPUT_BYTES = 32 * 1024 * 1024
METRICS = ("word_count", "distinct_forms", "entropy_bits", "mattr20",
           "words_per_line", "stanzas_per_100_words", "exclusive_form_fraction",
           "internal_rhyme_fraction", "line_end_rhyme_fraction",
           "single_lemma_candidate_fraction")


def _ratio(a,b):
    return a/b if b else None


def _rhyme(scope):
    counts = scope["written_rhyme"]
    # Exclude unestimated and identical written forms, not just negative matches.
    n = sum(counts[k] for k in RHYME[3:])
    return _ratio(n,n+counts["no_match"])


def _values(profile, relation):
    l,s,m = profile["lexicon"],profile["structure"],profile["morphology"]
    n = l["word_count"]
    return dict(zip(METRICS, (
        n,l["distinct_word_forms"],l["entropy_bits"],
        l["moving_ttr"]["mean_type_token_ratio"],
        _ratio(n,s["lyric_line_count"]),
        _ratio(100*s["stanza_count"],n),
        _ratio(l["collection_exclusive_form_count"],l["distinct_word_forms"]),
        _rhyme(relation["scopes"]["within_line"]),
        _rhyme(relation["scopes"]["line_end"]),
        m["single_candidate_token_fraction"] if m is not None else None,
    )))


def _mean(values):
    return math.fsum(values)/len(values) if values else None


def _distribution(values, total):
    n = len(values)
    q = quantiles(values,n=4,method="inclusive") if n>1 else (
        [values[0]]*3 if n else [None]*3)
    return {"defined_count":n,"undefined_count":total-n,
            "mean":_mean(values),"minimum":min(values) if n else None,
            "q1":q[0],"median":median(values) if n else None,"q3":q[2],
            "maximum":max(values) if n else None}


def _pearson(pairs):
    n = len(pairs)
    if n<3:
        return {"defined_unit_count":n,"pearson_r":None,"status":"insufficient_units"}
    x,y = zip(*pairs)
    mx,my = _mean(x),_mean(y)
    dx,dy = [v-mx for v in x],[v-my for v in y]
    sx,sy = math.fsum(v*v for v in dx),math.fsum(v*v for v in dy)
    if not sx or not sy or min(x)==max(x) or min(y)==max(y):
        return {"defined_unit_count":n,"pearson_r":None,"status":"constant_metric"}
    r = math.fsum(a*b for a,b in zip(dx,dy))/math.sqrt(sx*sy)
    return {"defined_unit_count":n,"pearson_r":max(-1.,min(1.,r)),"status":"computed"}


def _compare(groups):
    # Each group receives one unit of weight. For correlations, both group
    # means use exactly the same pairwise-complete members.
    result = {}
    for key in METRICS:
        means = []
        for g in groups:
            vals = [v[key] for v in g if v[key] is not None]
            if vals:
                means.append(_mean(vals))
        result[key] = _distribution(means,len(groups))
    correlations = []
    for a,b in combinations(METRICS,2):
        pairs = []
        member_count = 0
        for g in groups:
            both = [(v[a],v[b]) for v in g if v[a] is not None and v[b] is not None]
            if both:
                member_count += len(both)
                x,y = zip(*both)
                pairs.append((_mean(x),_mean(y)))
        correlations.append({"metrics":[a,b],"contributing_text_count":member_count,
                             **_pearson(pairs)})
    return {"unit_count":len(groups),"distributions":result,"correlations":correlations}


def _study(catalog, objects, *, analyze=None, version=None):
    profiles = _assemble(catalog,objects,include_metadata=False,analyze=analyze,version=version)
    # Written relations need no second native analysis: morphology already
    # supplies the single-candidate fraction independently.
    relations = _relations(catalog,objects,limit=1,include_terms=False)
    versions = _versions(catalog,objects,include_metadata=False)
    ids = ["lyrics:"+d for d in sorted(objects)]
    for report,rows in ((profiles,profiles["profiles"]),(relations,relations["records"]),
                        (versions,versions["records"])):
        if (report["source_manifest_sha256"]!=catalog["manifest_sha256"]
                or report["source_inventory"]!=catalog["inventory"]
                or [r["record_id"] for r in rows]!=ids):
            raise ValueError("inconsistent style source evidence")
    group_for = {}
    for component in versions["components"]:
        members = component["record_ids"]
        if len(members)<2 or len(members)!=component["record_count"]:
            raise ValueError("invalid version component")
        for rid in members:
            if rid not in ids or rid in group_for:
                raise ValueError("invalid version component membership")
            group_for[rid] = members[0]
    rows = []
    grouped = {}
    for rid,p,r,v in zip(ids,profiles["profiles"],relations["records"],versions["records"]):
        n = p["lexicon"]["word_count"]
        if n!=r["word_count"] or n!=v["word_count"]:
            raise ValueError("inconsistent style token accounting")
        if (rid in group_for)!=(v["selected_degree"]>0):
            raise ValueError("inconsistent component coverage")
        values = _values(p,r)
        key = group_for.get(rid,rid)
        rows.append({"record_id":rid,"group_id":key,"metrics":values})
        grouped.setdefault(key,[]).append(values)
    inv = catalog["inventory"]
    if sum(r["metrics"]["word_count"] for r in rows)!=inv["unique_word_tokens"]:
        raise ValueError("inconsistent corpus token accounting")
    text = _compare([[r["metrics"]] for r in rows])
    family = _compare(list(grouped.values()))
    deltas = {}
    for key in METRICS:
        a,b = text["distributions"][key]["mean"],family["distributions"][key]["mean"]
        deltas[key] = b-a if a is not None and b is not None else None
    return {
        "schema":"klone.local_lyric_style_study.v1",
        "source_manifest_sha256":catalog["manifest_sha256"],"source_inventory":inv,
        "source_report_digests":{"profiles":_digest(profiles),"written_relations":_digest(relations),
                                 "versions":_digest(versions)},
        "backend":profiles["backend"],
        "method":{"native":analyze is not None,"metrics":list(METRICS),
                  "within_line_window":5,"line_end_max_stanza_distance":3,
                  "rhyme_denominator":"estimated_distinct_form_pairs",
                  "quartiles":"inclusive","correlation":"pearson_pairwise_complete_minimum_3_units",
                  "group_pair_means":"same_pairwise_complete_members",
                  "group_definition":"V16.4 candidate components plus singletons"},
        "summary":{"unique_text_count":len(rows),"word_count":inv["unique_word_tokens"],
                   "candidate_component_count":len(versions["components"]),
                   "singleton_count":versions["summary"]["isolated_text_count"],
                   "group_count":len(grouped)},
        "scenarios":{"equal_text":text,"equal_candidate_group":family},
        "group_minus_text_mean_delta":deltas,"records":rows,
        "groups":[{"group_id":k,"text_count":len(v)} for k,v in sorted(grouped.items())],
        "limitations":[
            "Descriptive within-corpus metrics, not quality scores, personality traits, language identification or author verification.",
            "Candidate groups are exploratory transitive components, not confirmed song families.",
            "Equal-group scenario averages observed text metrics within each group; it does not reconstruct or remove lyrics.",
            "Group correlations use means over identical pairwise-complete members, not imputed values. Different metric pairs may have different support.",
            "No p-values, causal claims, calibrated statistical inference or automatic clustering.",
            "Length-related metrics can correlate mechanically. Rhyme candidates are written estimates; incomplete or absent estimates are excluded.",
            "Native single-lemma agreement is not contextual accuracy. Without native analysis the metric is undefined.",
            "Quartiles summarize text values or group means; they are not token-weighted.",
            "Source reports are generated locally with no term disclosure. No release metadata, network or source mutation. Hashes are not anonymization.",
            "Inherits V16.4 exhaustive pair budget; larger collections require an indexed alternative."]}


def style_study(manifest, *, native=False):
    if type(native) is not bool:
        raise ValueError("native must be boolean")
    prepared = _prepare(manifest)
    if not native:
        return _study(*prepared)
    try:
        from libvoikko import Voikko, VoikkoException
    except ImportError as exc:
        raise ValueError("optional libvoikko unavailable; no fallback used") from exc
    try:
        version = Voikko.getVersion()
        if not isinstance(version,str) or not version or len(version)>128:
            raise ValueError("invalid backend version")
        engine = Voikko("fi")
        try:
            return _study(*prepared,analyze=engine.analyze,version=version)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("native analysis failed; no fallback used") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--native",action="store_true")
    a = p.parse_args(argv)
    try:
        raw = _json(style_study(a.manifest,native=a.native))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("style report output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Lyric style study failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
