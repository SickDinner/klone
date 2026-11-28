"""Evaluate local lemma candidates against explicit reference form/lemma pairs."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import stat

from .local_art_lyrics_study import _words
from .local_lyric_archive_import import _unique_keys, _json
from .local_lyric_morphology import _candidate_result, MAX_WORD_CHARS, MAX_CANDIDATE_CHARS

INPUT_SCHEMA = "klone.lyric_lemma_reference.v1"
MAX_BYTES = 4 * 1024 * 1024
MAX_CASES = 10000
OUTCOMES = ("single_hit", "single_miss", "ambiguous_hit", "ambiguous_miss",
            "no_analysis", "incomplete_analysis", "unsupported_length")


def _form(value, maximum):
    if (not isinstance(value,str) or not 1<=len(value)<=maximum
            or _words(value)!=[value]):
        raise ValueError("expected one normalized written form")
    return value


def _read_reference(path):
    p = Path(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("expected regular reference file")
    with p.open("rb") as f:
        raw = f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("reference byte budget exceeded")
    root = json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_unique_keys)
    if (not isinstance(root,dict) or set(root)!={"schema","cases"}
            or root["schema"]!=INPUT_SCHEMA):
        raise ValueError("invalid reference schema")
    cases = root["cases"]
    if not isinstance(cases,list) or not 1<=len(cases)<=MAX_CASES:
        raise ValueError("invalid reference case count")
    rows = []
    seen = set()
    for row in cases:
        if not isinstance(row,dict) or set(row)!={"form","expected_lemma"}:
            raise ValueError("invalid reference case fields")
        pair = (_form(row["form"],512),_form(row["expected_lemma"],MAX_WORD_CHARS))
        if pair in seen:
            raise ValueError("duplicate reference pair")
        seen.add(pair)
        rows.append(pair)
    return hashlib.sha256(raw).hexdigest(),rows


def _ratio(n,d):
    return n/d if d else None


def _evaluate(reference_sha, cases, *, analyze, version, include_terms):
    results = {}
    chars = 0
    for form in sorted({w for w,_ in cases}):
        state, candidates = _candidate_result(form,analyze)
        chars += sum(map(len,candidates))
        if chars>MAX_CANDIDATE_CHARS:
            raise ValueError("validation candidate character budget exceeded")
        results[form] = (state,candidates)
    outcomes = Counter()
    records = []
    disclosed_chars = 0
    for index,(form,expected) in enumerate(cases,1):
        state,candidates = results[form]
        hit = expected in candidates
        if state=="single_candidate":
            outcome = "single_hit" if hit else "single_miss"
        elif state=="ambiguous":
            outcome = "ambiguous_hit" if hit else "ambiguous_miss"
        else:
            outcome = state
        outcomes[outcome] += 1
        row = {"case_index":index,"backend_state":state,"outcome":outcome,
               "candidate_count":len(candidates),"expected_lemma_present":hit}
        if include_terms:
            disclosed_chars += len(form)+len(expected)+sum(map(len,candidates))
            if disclosed_chars>MAX_CANDIDATE_CHARS:
                raise ValueError("validation disclosure character budget exceeded")
            row.update(form=form,expected_lemma=expected,candidate_lemmas=list(candidates))
        records.append(row)
    n = len(cases)
    single = outcomes["single_hit"]+outcomes["single_miss"]
    ambiguous = outcomes["ambiguous_hit"]+outcomes["ambiguous_miss"]
    covered = single+ambiguous
    hits = outcomes["single_hit"]+outcomes["ambiguous_hit"]
    canonical = json.dumps(results,sort_keys=True,ensure_ascii=True,
                           separators=(",",":"),allow_nan=False).encode()
    return {"schema":"klone.local_lyric_linguistic_validation.v1",
            "source_reference_sha256":reference_sha,
            "backend":{"name":"libvoikko","language":"fi","reported_library_version":version,
                       "dictionary_content_verified":False,
                       "candidate_snapshot_sha256":hashlib.sha256(canonical).hexdigest()},
            "method":{"unit":"explicit_distinct_form_expected_lemma_pair",
                      "normalization":"V14.9 written forms",
                      "reference_status":"owner_supplied_unverified",
                      "contextual_disambiguation":False,"include_terms":include_terms,
                      "max_cases":MAX_CASES,"max_candidate_chars":MAX_CANDIDATE_CHARS},
            "summary":{"case_count":n,"distinct_form_count":len(results),
                       "analyzer_call_count":sum(len(w)<=MAX_WORD_CHARS for w in results),
                       "outcome_counts":{s:outcomes[s] for s in OUTCOMES},
                       "covered_case_count":covered,"expected_lemma_hit_count":hits,
                       "single_candidate_case_count":single,
                       "candidate_coverage":_ratio(covered,n),
                       "expected_lemma_hit_fraction":_ratio(hits,n),
                       "hit_fraction_among_covered":_ratio(hits,covered),
                       "single_candidate_hit_fraction_all_cases":_ratio(outcomes["single_hit"],n),
                       "single_candidate_hit_fraction_among_single":_ratio(outcomes["single_hit"],single)},
            "records":records,
            "limitations":[
                "Reference cases are supplied labels, not independently certified or representative samples.",
                "One expected lemma per case; different expected lemmas for the same form are allowed.",
                "Additional returned candidates are not judged false merely because they are not the expected lemma.",
                "Hit means expected lemma occurs in the isolated-word candidate set; no contextual choice is evaluated.",
                "Coverage counts nonempty complete candidate sets only.",
                "Cases are equally weighted distinct form/lemma pairs, not corpus token frequencies.",
                "No estimates of general Finnish accuracy, significance or confidence intervals.",
                "Default omits form and lemma strings; hashes are not anonymization.",
                "Dictionary bytes are not independently verified. No network, automatic installation or source mutation."]}


def validate_lemmas(reference, *, include_terms=False):
    if type(include_terms) is not bool:
        raise ValueError("include_terms must be boolean")
    reference_sha,cases = _read_reference(reference)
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
            return _evaluate(reference_sha,cases,analyze=engine.analyze,version=version,
                             include_terms=include_terms)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("local Voikko analysis failed; no fallback used") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference")
    p.add_argument("--include-terms",action="store_true")
    a = p.parse_args(argv)
    try:
        report = validate_lemmas(a.reference,include_terms=a.include_terms)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Linguistic validation failed: "+str(exc)+"\n")
    print(_json(report),end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
