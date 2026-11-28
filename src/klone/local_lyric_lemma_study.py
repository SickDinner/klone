"""Bounded descriptive lyric lemma mapping using an explicit local dictionary."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import heapq
import json
from pathlib import Path
import stat

from .local_art_lyrics_study import _words
from .local_lyric_archive_import import _prepare, _unique_keys, _json
from .local_lyric_corpus_lexicon import _tokens, _distribution, _ratio

MAX_DICTIONARY_BYTES = 8 * 1024 * 1024
MAX_FORMS = 100000
MAX_CANDIDATES = 8
MAX_FORM_LENGTH = 256
MAX_EXAMPLES = 100
STATES = ("single_candidate", "ambiguous", "unmapped")


def _form(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= MAX_FORM_LENGTH
            or _words(value) != [value]):
        raise ValueError("dictionary terms must be single normalized written forms")
    return value


def _dictionary(path):
    p = Path(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("expected regular local dictionary file")
    with p.open("rb") as f:
        data = f.read(MAX_DICTIONARY_BYTES + 1)
    if len(data) > MAX_DICTIONARY_BYTES:
        raise ValueError("dictionary byte budget exceeded")
    root = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    if (not isinstance(root, dict) or set(root) != {"schema", "entries"}
            or root["schema"] != "klone.lyric_lemma_dictionary.v1"):
        raise ValueError("invalid dictionary schema")
    entries = root["entries"]
    if not isinstance(entries, dict) or len(entries) > MAX_FORMS:
        raise ValueError("invalid dictionary entry count")
    result = {}
    for word, candidates in entries.items():
        _form(word)
        if not isinstance(candidates, list) or not 1 <= len(candidates) <= MAX_CANDIDATES:
            raise ValueError("invalid lemma candidate count")
        values = tuple(sorted(_form(v) for v in candidates))
        if len(set(values)) != len(values):
            raise ValueError("duplicate lemma candidate")
        result[word] = values
    return hashlib.sha256(data).hexdigest(), result


def _state(candidates):
    if not candidates:
        return "unmapped"
    return "single_candidate" if len(candidates) == 1 else "ambiguous"


def _account(counts, dictionary):
    buckets = Counter()
    forms = Counter()
    mapped_forms = Counter()
    lemmas = Counter()
    for word, n in counts.items():
        candidates = dictionary.get(word, ())
        state = _state(candidates)
        buckets[state] += n
        forms[state] += 1
        if state == "single_candidate":
            mapped_forms[word] = n
            lemmas[candidates[0]] += n
    n = sum(counts.values())
    matched = buckets["single_candidate"]
    return {"word_count": n, "distinct_word_forms": len(counts),
            "token_counts": {s: buckets[s] for s in STATES},
            "form_counts": {s: forms[s] for s in STATES},
            "single_candidate_token_fraction": _ratio(matched, n),
            "single_candidate_form_fraction": _ratio(forms["single_candidate"], len(counts)),
            "matched_surface_distribution": _distribution(mapped_forms),
            "candidate_lemma_distribution": _distribution(lemmas),
            "matched_form_reduction_count": len(mapped_forms)-len(lemmas),
            "matched_form_reduction_fraction": _ratio(len(mapped_forms)-len(lemmas),len(mapped_forms))}, lemmas


def lemma_study(manifest, dictionary, *, limit=20, include_terms=False):
    if type(limit) is not int or not 1 <= limit <= MAX_EXAMPLES:
        raise ValueError("example limit must be an integer from 1 to 100")
    if type(include_terms) is not bool:
        raise ValueError("include_terms must be boolean")
    dictionary_sha, mapping = _dictionary(dictionary)
    return _from_prepared(*_prepare(manifest), dictionary_sha=dictionary_sha,
                          mapping=mapping, limit=limit, include_terms=include_terms)


def _from_prepared(catalog, objects, *, dictionary_sha, mapping, limit, include_terms):
    counts = Counter()
    lemma_support = Counter()
    records = []
    for digest, (data, expected) in sorted(objects.items()):
        words = _tokens(data)
        if len(words) != expected:
            raise ValueError("inconsistent token count")
        local = Counter(words)
        counts.update(local)
        profile, lemmas = _account(local, mapping)
        lemma_support.update(lemmas.keys())
        records.append({"record_id": "lyrics:"+digest, **profile})
    summary, lemmas = _account(counts, mapping)
    summary["unique_text_count"] = len(records)
    summary["used_dictionary_form_count"] = sum(w in mapping for w in counts)
    summary["unused_dictionary_form_count"] = len(mapping)-summary["used_dictionary_form_count"]
    examples = {}
    omitted = {}
    for state in ("ambiguous", "unmapped"):
        keys = heapq.nsmallest(limit, (w for w in counts if _state(mapping.get(w,())) == state),
                               key=lambda w: (-counts[w],w))
        rows = []
        for i,w in enumerate(keys,1):
            row = {"rank":i,"token_count":counts[w],"candidate_count":len(mapping.get(w,()))}
            if include_terms:
                row["normalized_word"] = w
                row["candidate_lemmas"] = list(mapping.get(w,()))
            rows.append(row)
        examples[state] = rows
        omitted[state] = summary["form_counts"][state]-len(rows)
    keys = heapq.nsmallest(limit, lemmas, key=lambda w: (-lemmas[w],-lemma_support[w],w))
    lemma_examples = []
    for i,w in enumerate(keys,1):
        row = {"rank":i,"token_count":lemmas[w],"text_support_count":lemma_support[w]}
        if include_terms:
            row["candidate_lemma"] = w
        lemma_examples.append(row)
    omitted["candidate_lemmas"] = len(lemmas)-len(keys)
    if summary["word_count"] != catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent corpus accounting")
    return {"schema":"klone.local_lyric_lemma_study.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_dictionary_sha256":dictionary_sha,
            "source_inventory":catalog["inventory"],
            "dictionary_inventory":{"form_count":len(mapping),
                "single_candidate_form_count":sum(len(v)==1 for v in mapping.values()),
                "ambiguous_form_count":sum(len(v)>1 for v in mapping.values())},
            "method":{"unit":"unique_exact_utf8_text",
                      "normalization":"V14.9 written forms",
                      "mapping":"explicit_owner_supplied_unverified_dictionary",
                      "contextual_disambiguation":False,
                      "include_terms":include_terms,"example_limit":limit},
            "summary":summary,"records":records,
            "candidate_lemma_examples":lemma_examples,
            "ambiguous_form_examples":examples["ambiguous"],
            "unmapped_form_examples":examples["unmapped"],
            "examples_omitted":omitted,
            "limitations":[
                "A single supplied candidate is not a linguistically verified lemma.",
                "Ambiguous and unmapped tokens are excluded from both matched-subset distributions, not guessed.",
                "Matched surface and candidate lemma distributions use the same token subset; coverage is explicit.",
                "No automatic compound splitting, stemming, derivational families, language detection or contextual parsing.",
                "Exact-byte duplicates count once; partial texts remain as supplied.",
                "Default omits terms and release metadata; hashes are not anonymization.",
                "No network or source writes. Rankings are descriptive, not quality scores."]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("dictionary")
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--include-terms",action="store_true")
    a = p.parse_args(argv)
    try:
        report = lemma_study(a.manifest,a.dictionary,limit=a.limit,include_terms=a.include_terms)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Lyric lemma study failed: "+str(exc)+"\n")
    print(_json(report),end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
