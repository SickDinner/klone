"""Descriptive Finnish morphology attributes and annotated wordbase candidates."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import heapq
import json
import re

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_corpus_lexicon import _tokens
from .local_lyric_morphology import MAX_FORMS, MAX_ANALYSES, MAX_WORD_CHARS

FEATURES = ("CLASS", "SIJAMUOTO", "NUMBER", "MOOD", "PERSON", "TENSE", "WORDBASES")
STATES = ("consensus", "ambiguous", "missing", "incomplete", "unsupported", "no_analysis", "unsupported_length")
MAX_VALUE_CHARS = 2048
MAX_TOTAL_CHARS = 4000000
MAX_EXAMPLES = 100
# Conservative subset of the observed Morpho annotation format.
SEGMENT = re.compile(r"\+([^\W\d_]+)(?:\((\+?[^\W\d_]+)\))?", re.UNICODE)
LABEL = re.compile(r"[a-zA-Z0-9_-]{1,80}")


def _segments(value):
    pos = 0
    parts = []
    while pos < len(value):
        m = SEGMENT.match(value,pos)
        if m is None:
            return None
        surface, annotation = m.groups()
        parts.append((surface,annotation))
        pos = m.end()
    return tuple(parts) if parts else None


def _feature(rows, field):
    if not rows:
        return "no_analysis", ()
    values = []
    for row in rows:
        value = row.get(field)
        if value is None or value == "":
            continue
        if not isinstance(value,str) or len(value)>MAX_VALUE_CHARS:
            return "unsupported", ()
        if field == "WORDBASES":
            if _segments(value) is None:
                return "unsupported", ()
        elif not LABEL.fullmatch(value):
            return "unsupported", ()
        values.append(value)
    if not values:
        return "missing", ()
    if len(values) != len(rows):
        return "incomplete", ()
    distinct = tuple(sorted(set(values)))
    return ("consensus" if len(distinct)==1 else "ambiguous"), distinct


def _capture_features(word, analyze):
    if len(word)>MAX_WORD_CHARS:
        return {f:("unsupported_length",()) for f in FEATURES}
    rows = analyze(word)
    if (not isinstance(rows,list) or len(rows)>MAX_ANALYSES
            or any(not isinstance(r,dict) for r in rows)):
        raise ValueError("invalid morphology analysis result")
    return {f:_feature(rows,f) for f in FEATURES}


def _profile(counts, results):
    profile = {}
    for field in FEATURES:
        tokens = Counter()
        forms = Counter()
        labels = Counter()
        for w,n in counts.items():
            state, values = results[w][field]
            tokens[state] += n
            forms[state] += 1
            if state=="consensus" and field!="WORDBASES":
                labels[values[0]] += n
        profile[field] = {
            "token_counts":{s:tokens[s] for s in STATES},
            "form_counts":{s:forms[s] for s in STATES},
            "consensus_value_token_counts":dict(sorted(labels.items()))}
    return profile


def _from_prepared(catalog, objects, *, analyze, version, limit, include_terms):
    aggregate = Counter()
    locals_ = []
    for digest,(data,expected) in sorted(objects.items()):
        words = _tokens(data)
        if len(words)!=expected:
            raise ValueError("inconsistent token count")
        counts = Counter(words)
        aggregate.update(counts)
        if len(aggregate)>MAX_FORMS:
            raise ValueError("word structure form budget exceeded")
        locals_.append((digest,counts))
    if sum(aggregate.values())!=catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent corpus token accounting")
    results = {}
    chars = 0
    groups = {"annotated_bases":{}, "annotated_affixes":{}}
    for w in sorted(aggregate):
        features = _capture_features(w,analyze)
        chars += sum(len(v) for _,values in features.values() for v in values)
        if chars>MAX_TOTAL_CHARS:
            raise ValueError("word structure character budget exceeded")
        results[w] = features
        state, values = features["WORDBASES"]
        if state=="consensus":
            for _,annotation in _segments(values[0]):
                if annotation is None:
                    continue
                kind = "annotated_affixes" if annotation.startswith("+") else "annotated_bases"
                groups[kind].setdefault(annotation,set()).add(w)
    rankings = {}
    for kind, members in groups.items():
        keys = heapq.nsmallest(limit,members,
            key=lambda k:(-len(members[k]),-sum(aggregate[w] for w in members[k]),k))
        examples = []
        for rank,k in enumerate(keys,1):
            forms = members[k]
            row = {"rank":rank,"distinct_form_count":len(forms),
                   "token_count":sum(aggregate[w] for w in forms)}
            if include_terms:
                row["annotation"] = k
                row["form_examples"] = sorted(forms)[:limit]
                row["form_examples_omitted"] = max(0,len(forms)-limit)
            examples.append(row)
        rankings[kind] = {"distinct_annotation_count":len(members),
                          "examples_omitted":len(members)-len(keys),"examples":examples}
    canonical = json.dumps(results,sort_keys=True,ensure_ascii=True,
                           separators=(",",":"),allow_nan=False).encode()
    return {"schema":"klone.local_lyric_word_structure.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_inventory":catalog["inventory"],
            "backend":{"name":"libvoikko","language":"fi","reported_library_version":version,
                       "dictionary_content_verified":False,
                       "feature_snapshot_sha256":hashlib.sha256(canonical).hexdigest()},
            "method":{"features":list(FEATURES),"unit":"unique_exact_utf8_text",
                      "include_terms":include_terms,"example_limit":limit,
                      "max_distinct_forms":MAX_FORMS,"max_total_candidate_chars":MAX_TOTAL_CHARS,
                      "contextual_disambiguation":False},
            "summary":{"word_count":sum(aggregate.values()),"distinct_word_forms":len(aggregate),
                       "unique_text_count":len(locals_),
                       "analyzer_call_count":sum(len(w)<=MAX_WORD_CHARS for w in aggregate),
                       "features":_profile(aggregate,results)},
            "annotation_groups":rankings,
            "records":[{"record_id":"lyrics:"+d,"word_count":sum(c.values()),
                        "features":_profile(c,results)} for d,c in locals_],
            "limitations":[
                "Consensus means agreement across returned analyses for one attribute, not contextual correctness.",
                "Missing attributes may be inapplicable; incomplete means absent from some returned readings.",
                "Only a conservative subset of WORDBASES syntax is parsed; unsupported annotations are excluded.",
                "Groups are exact explicitly annotated components of unanimous structures, not verified etymological families.",
                "Unannotated segments are not inferred. No grouping across ambiguous structures.",
                "Affix sharing does not imply common lexical ancestry; group token counts can overlap.",
                "Default omits word and annotation strings and release metadata; hashes are not anonymization.",
                "Dictionary bytes are not verified; native library and dictionary must already be available locally."]}


def word_structure_study(manifest, *, limit=20, include_terms=False):
    if type(limit) is not int or not 1<=limit<=MAX_EXAMPLES or type(include_terms) is not bool:
        raise ValueError("invalid example limit or term disclosure")
    prepared = _prepare(manifest)
    try:
        from libvoikko import Voikko, VoikkoException
    except ImportError as exc:
        raise ValueError("optional libvoikko Python binding unavailable; no fallback used") from exc
    try:
        version = Voikko.getVersion()
        if not isinstance(version,str) or not version or len(version)>128:
            raise ValueError("invalid backend version")
        engine = Voikko("fi")
        try:
            return _from_prepared(*prepared,analyze=engine.analyze,version=version,
                                  limit=limit,include_terms=include_terms)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("local Voikko analysis failed; no fallback used") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--include-terms",action="store_true")
    a = p.parse_args(argv)
    try:
        report = word_structure_study(a.manifest,limit=a.limit,include_terms=a.include_terms)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Word structure study failed: "+str(exc)+"\n")
    print(_json(report),end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
