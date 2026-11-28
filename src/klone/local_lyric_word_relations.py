"""Bounded local lyric word-pair study; written resemblance is not semantics."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import hashlib
import json

from .local_lyric_archive_import import _prepare, _json
from .local_art_lyrics_study import _words, SECTION
from .finnish_poetry_patterns import _profile, _pair
from .local_lyric_morphology import _candidate_result, MAX_FORMS, MAX_WORD_CHARS, MAX_ANALYSES
from .local_lyric_word_structure import _feature, _segments

MAX_PAIR_VISITS = 2000000
MAX_ANNOTATION_CHARS = 4000000
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
RHYME = ("unestimated", "identical_word", "no_match", "one_nucleus", "two_nuclei", "three_or_more_nuclei")
RELATION = ("not_requested", "unresolved", "shared", "distinct")
SCOPES = ("within_line", "line_end")
CHANNELS = ("written_rhyme", "lemma", "annotated_base", "annotated_affix")


def _rows(data):
    active = []
    for number, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
        words = [] if SECTION.fullmatch(line.strip()) else _words(line)
        if not words:
            if active:
                yield active
                active = []
        else:
            active.append((number, words))
    if active:
        yield active


def _native(word, analyze):
    if len(word) > MAX_WORD_CHARS:
        return None, None, None
    rows = analyze(word)
    if (not isinstance(rows, list) or len(rows) > MAX_ANALYSES
            or any(not isinstance(r, dict) for r in rows)):
        raise ValueError("invalid native analysis result")
    state, candidates = _candidate_result(word, lambda _: rows)
    lemma = frozenset(candidates) if state == "single_candidate" else None
    state, values = _feature(rows, "WORDBASES")
    bases = affixes = None
    if state == "consensus":
        annotations = [a for _, a in _segments(values[0]) if a is not None]
        bases = frozenset(a for a in annotations if not a.startswith("+"))
        affixes = frozenset(a for a in annotations if a.startswith("+"))
    return lemma, bases, affixes


def _relation(a, b, requested):
    if not requested:
        return "not_requested"
    if a is None or b is None:
        return "unresolved"
    return "shared" if a & b else "distinct"


def _tally():
    return {s: {"pair_count": 0, "excluded_identical": 0,
                **{k: Counter() for k in CHANNELS},
                "joint_counts": Counter()} for s in SCOPES}


def _finish(tally):
    result = {}
    for scope, t in tally.items():
        n = t["pair_count"] - t["excluded_identical"]
        if any(sum(t[k].values()) != n for k in (*CHANNELS, "joint_counts")):
            raise ValueError("inconsistent pair accounting")
        result[scope] = {
            "pair_count": t["pair_count"], "excluded_identical": t["excluded_identical"],
            "distinct_form_pair_count": n,
            "written_rhyme": {k: t["written_rhyme"][k] for k in RHYME},
            **{c: {k: t[c][k] for k in RELATION} for c in CHANNELS[1:]},
            "joint_counts": [{"states": list(k), "pair_count": v}
                             for k, v in sorted(t["joint_counts"].items())],
        }
    return result


def _from_prepared(catalog, objects, *, analyze=None, version=None, window=5,
                   limit=20, include_terms=False):
    counts = Counter()
    records = []
    for digest, (data, expected) in sorted(objects.items()):
        stanzas = list(_rows(data))
        n = sum(len(w) for stanza in stanzas for _, w in stanza)
        if n != expected:
            raise ValueError("inconsistent word accounting")
        for stanza in stanzas:
            for _, words in stanza:
                counts.update(words)
        if len(counts) > MAX_FORMS:
            raise ValueError("word relation form budget exceeded")
        records.append((digest, stanzas, n))
    if sum(counts.values()) != catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent corpus accounting")
    written = {}
    native = {}
    chars = 0
    for word in sorted(counts):
        written[word] = _profile(word) if len(word) <= MAX_WORD_CHARS else (word, {"flags":[]}, [], None)
        native[word] = _native(word, analyze) if analyze is not None else (None, None, None)
        chars += sum(len(v) for group in native[word] if group is not None for v in group)
        if chars > MAX_ANNOTATION_CHARS:
            raise ValueError("annotation character budget exceeded")
    total = _tally()
    examples = {s: [] for s in SCOPES}
    candidate_events = Counter()
    rows = []
    visits = 0

    def visit(scope, a, b, position_a, position_b, rid, local):
        nonlocal visits
        visits += 1
        if visits > MAX_PAIR_VISITS:
            raise ValueError("word relation pair budget exceeded")
        for t in (total[scope], local[scope]):
            t["pair_count"] += 1
        if a == b:
            for t in (total[scope], local[scope]):
                t["excluded_identical"] += 1
            return
        states = (_pair(written[a], written[b]), *(
            _relation(x, y, analyze is not None) for x,y in zip(native[a], native[b])))
        for t in (total[scope], local[scope]):
            for key, state in zip(CHANNELS, states):
                t[key][state] += 1
            t["joint_counts"][states] += 1
        if states[0] in RHYME[3:] or "shared" in states[1:]:
            candidate_events[scope] += 1
            if len(examples[scope]) < limit:
                row = {"record_id": rid, "positions": [list(position_a), list(position_b)],
                       "states": dict(zip(CHANNELS, states)),
                       "either_written_profile_flagged": bool(written[a][1]["flags"] or written[b][1]["flags"])}
                if include_terms:
                    row["normalized_words"] = [a,b]
                examples[scope].append(row)

    for digest, stanzas, n in records:
        rid = "lyrics:"+digest
        local = _tally()
        for stanza in stanzas:
            for line, words in stanza:
                for i, a in enumerate(words):
                    for j in range(i+1, min(len(words), i+window+1)):
                        visit("within_line", a, words[j], (line,i+1), (line,j+1), rid, local)
            for i, (line, words) in enumerate(stanza):
                for other, following in stanza[i+1:i+4]:
                    visit("line_end", words[-1], following[-1], (line,len(words)),
                          (other,len(following)), rid, local)
        rows.append({"record_id":rid, "word_count":n, "scopes":_finish(local)})
    snapshot = {w:[sorted(g) if g is not None else None for g in groups]
                for w,groups in native.items()} if analyze is not None else None
    backend = None if snapshot is None else {
        "name":"libvoikko", "language":"fi", "reported_library_version":version,
        "dictionary_content_verified":False,
        "relation_snapshot_sha256":hashlib.sha256(json.dumps(
            snapshot,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()}
    return {
        "schema":"klone.local_lyric_word_relations.v1",
        "source_manifest_sha256":catalog["manifest_sha256"],
        "source_inventory":catalog["inventory"], "backend":backend,
        "method":{"unit":"unique_exact_utf8_text","within_line_window":window,
                  "line_end_max_stanza_distance":3, "include_terms":include_terms,
                  "native":analyze is not None, "example_limit_per_scope":limit,
                  "max_pair_visits":MAX_PAIR_VISITS, "joint_state_order":list(CHANNELS)},
        "summary":{"word_count":sum(counts.values()),"distinct_word_forms":len(counts),
                   "unique_text_count":len(rows),"pair_visits":visits,
                   "analyzer_call_count":sum(len(w)<=MAX_WORD_CHARS for w in counts) if analyze is not None else 0,
                   "scopes":_finish(total)},
        "records":rows, "examples":examples,
        "examples_omitted":{s:candidate_events[s]-len(examples[s]) for s in SCOPES},
        "limitations":[
            "Written suffix estimates reuse V12.3 primary syllable candidates on V14.9 normalized tokens; not verified phonetic rhymes.",
            "Different tokenization and bounded within-line window mean counts need not match V12.3.",
            "Only local occurrence pairs are counted; no crossing stanza boundaries or texts.",
            "Identical written forms are excluded before channel accounting.",
            "Shared lemma requires a single candidate on both sides. Shared base or affix requires independently unanimous parseable WORDBASES on both sides.",
            "Distinct means no shared annotation under this rule, not proof of unrelated meanings or ancestry. Empty explicit annotation sets are allowed.",
            "Shared affix is not a lexical family. Joint states are descriptive intersections, not semantic or aesthetic scores.",
            "Native analysis is opt-in and does not disambiguate context. Missing data is not a negative result.",
            "Examples are first qualifying occurrence pairs in deterministic digest and position traversal, not ranked best rhymes.",
            "No network, source mutation, raw lyrics or inferred authorship. Hashes and positions are not anonymization."]}


def relation_study(manifest, *, window=5, limit=20, include_terms=False, native=False):
    if type(window) is not int or not 1<=window<=10 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid window or example limit")
    if type(include_terms) is not bool or type(native) is not bool:
        raise ValueError("flags must be boolean")
    prepared = _prepare(manifest)
    kw = dict(window=window, limit=limit, include_terms=include_terms)
    if not native:
        return _from_prepared(*prepared, **kw)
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
            return _from_prepared(*prepared, analyze=engine.analyze, version=version, **kw)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("native analysis failed; no fallback used") from exc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--window",type=int,default=5)
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--native",action="store_true")
    p.add_argument("--include-terms",action="store_true")
    a = p.parse_args(argv)
    try:
        report = relation_study(a.manifest,window=a.window,limit=a.limit,
                                native=a.native,include_terms=a.include_terms)
        raw = _json(report)
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("word relation output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Lyric word relations failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
