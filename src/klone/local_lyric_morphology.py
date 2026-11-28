"""Local Finnish written-form morphology study with optional libvoikko."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import heapq
import json
import unicodedata

from .local_art_lyrics_study import _words
from .local_lyric_archive_import import _prepare, _json
from .local_lyric_corpus_lexicon import _tokens
from .local_lyric_lemma_study import _account

MAX_FORMS = 100000
MAX_ANALYSES = 100
MAX_WORD_CHARS = 255
MAX_EXAMPLES = 100
MAX_CANDIDATE_CHARS = 4000000
STATES = ("single_candidate", "ambiguous", "no_analysis", "incomplete_analysis", "unsupported_length")


def _candidate_result(word, analyze):
    if len(word) > MAX_WORD_CHARS:
        return "unsupported_length", ()
    rows = analyze(word)
    if not isinstance(rows, list) or len(rows) > MAX_ANALYSES:
        raise ValueError("invalid morphology analysis result")
    if not rows:
        return "no_analysis", ()
    candidates = set()
    incomplete = False
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid morphology analysis row")
        value = row.get("BASEFORM")
        if not isinstance(value, str) or len(value) > MAX_WORD_CHARS:
            incomplete = True
            continue
        value = unicodedata.normalize("NFC", value.casefold())
        if not 1 <= len(value) <= MAX_WORD_CHARS or _words(value) != [value]:
            incomplete = True
            continue
        candidates.add(value)
    if incomplete:
        return "incomplete_analysis", ()
    values = tuple(sorted(candidates))
    return ("single_candidate" if len(values) == 1 else "ambiguous"), values


def _counts(counts, results):
    token_counts = Counter()
    form_counts = Counter()
    for word, n in counts.items():
        state = results[word][0]
        token_counts[state] += n
        form_counts[state] += 1
    return {"backend_token_counts": {s: token_counts[s] for s in STATES},
            "backend_form_counts": {s: form_counts[s] for s in STATES}}


def _from_prepared(catalog, objects, *, analyze, version, limit, include_terms):
    aggregate = Counter()
    local_counts = []
    for digest, (data, expected) in sorted(objects.items()):
        words = _tokens(data)
        if len(words) != expected:
            raise ValueError("inconsistent token count")
        counts = Counter(words)
        aggregate.update(counts)
        if len(aggregate) > MAX_FORMS:
            raise ValueError("morphology form budget exceeded")
        local_counts.append((digest, counts))
    if sum(aggregate.values()) != catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent corpus accounting")
    results = {}
    candidate_chars = 0
    for w in sorted(aggregate):
        state, candidates = _candidate_result(w, analyze)
        candidate_chars += sum(map(len,candidates))
        if candidate_chars > MAX_CANDIDATE_CHARS:
            raise ValueError("morphology candidate character budget exceeded")
        results[w] = (state, candidates)
    mapping = {w: candidates for w, (_, candidates) in results.items() if candidates}
    summary, _ = _account(aggregate, mapping)
    summary.update(_counts(aggregate, results))
    summary["unique_text_count"] = len(local_counts)
    summary["analyzer_call_count"] = len(aggregate)-summary["backend_form_counts"]["unsupported_length"]
    records = []
    for digest, counts in local_counts:
        profile, _ = _account(counts, mapping)
        records.append({"record_id":"lyrics:"+digest, **profile, **_counts(counts,results)})
    examples = {}
    omitted = {}
    for state in STATES:
        keys = heapq.nsmallest(limit, (w for w in aggregate if results[w][0] == state),
                               key=lambda w: (-aggregate[w],w))
        rows = []
        for rank, word in enumerate(keys,1):
            row = {"rank":rank,"token_count":aggregate[word],
                   "candidate_count":len(results[word][1])}
            if include_terms:
                row.update(normalized_word=word,candidate_lemmas=list(results[word][1]))
            rows.append(row)
        examples[state] = rows
        omitted[state] = summary["backend_form_counts"][state]-len(rows)
    canonical = json.dumps(results,sort_keys=True,ensure_ascii=True,
                           separators=(",",":"),allow_nan=False).encode()
    return {"schema":"klone.local_lyric_morphology.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_inventory":catalog["inventory"],
            "backend":{"name":"libvoikko","language":"fi","reported_library_version":version,
                       "dictionary_content_verified":False,
                       "candidate_snapshot_sha256":hashlib.sha256(canonical).hexdigest()},
            "method":{"unit":"unique_exact_utf8_text","normalization":"V14.9 written forms",
                      "one_call_per_supported_distinct_form":True,
                      "contextual_disambiguation":False,"include_terms":include_terms,
                      "example_limit_per_state":limit,"max_distinct_forms":MAX_FORMS,
                      "max_analyses_per_form":MAX_ANALYSES,
                      "max_candidate_chars":MAX_CANDIDATE_CHARS},
            "summary":summary,"records":records,"examples":examples,"examples_omitted":omitted,
            "limitations":[
                "Voikko returns isolated-word analyses, not contextually verified lemmas.",
                "A single normalized baseform may represent several morphological readings.",
                "Backend analysis limits may hide additional readings; absence is not completeness.",
                "Incomplete analyses are excluded entirely rather than selecting the remaining candidate.",
                "No analysis is not proof of an invalid word; written normalization may lose punctuation and case.",
                "V15.1 unmapped includes no analysis, incomplete analysis and unsupported length.",
                "Library version and normalized candidate snapshot do not identify the installed dictionary bytes.",
                "Results may differ between installations. No automatic installation, source mutation or network requests.",
                "Default omits terms and release metadata; hashes are not anonymization."]}


def morphology_study(manifest, *, limit=20, include_terms=False):
    if type(limit) is not int or not 1 <= limit <= MAX_EXAMPLES:
        raise ValueError("example limit must be an integer from 1 to 100")
    if type(include_terms) is not bool:
        raise ValueError("include_terms must be boolean")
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
            return _from_prepared(*prepared, analyze=engine.analyze, version=version,
                                  limit=limit, include_terms=include_terms)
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
        report = morphology_study(a.manifest,limit=a.limit,include_terms=a.include_terms)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Lyric morphology failed: "+str(exc)+"\n")
    print(_json(report),end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
