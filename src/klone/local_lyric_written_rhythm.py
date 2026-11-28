"""Local written syllable rhythm; not audio timing or verified pronunciation."""
from __future__ import annotations

import argparse
from collections import Counter
from statistics import median
import math

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_word_relations import _rows
from .finnish_syllable_study import syllabify_word

MAX_FORMS = 100000
MAX_WORD_CHARS = 255
MAX_LINE_RECORDS = 100000
MAX_OUTPUT_BYTES = 32 * 1024 * 1024


def _estimate(word):
    if len(word) > MAX_WORD_CHARS:
        return None, None, ("unsupported_length",)
    result = syllabify_word(word)
    p = result["candidate"]
    a = result["alternate"]
    return (len(p) if p is not None else None,
            len(a or p) if p is not None else None,
            tuple(result["flags"]))


def _line(number, words, cache):
    estimates = [cache[w] for w in words]
    supported = [(p,a) for p,a,_ in estimates if p is not None]
    flags = Counter(f for _,_,fs in estimates for f in fs)
    primary = sum(p for p,a in supported)
    alternate = sum(a for p,a in supported)
    complete = len(supported) == len(words)
    return {
        "source_line":number,"word_count":len(words),
        "estimated_word_count":len(supported),
        "unestimated_word_count":len(words)-len(supported),
        "flagged_word_count":sum(bool(fs) for _,_,fs in estimates),
        "alternate_word_count":sum(p!=a for p,a in supported),
        "primary_syllables_in_estimated_words":primary,
        "alternate_syllables_in_estimated_words":alternate,
        "complete_primary_syllables":primary if complete else None,
        "complete_alternate_syllables":alternate if complete else None,
        "flags":dict(sorted(flags.items())),
    }


def _stats(values):
    if not values:
        return {"count":0,"minimum":None,"maximum":None,"mean":None,"median":None,
                "population_sd":None,"histogram":{}}
    mean = math.fsum(values)/len(values)
    return {"count":len(values),"minimum":min(values),"maximum":max(values),
            "mean":mean,"median":median(values),
            "population_sd":math.sqrt(math.fsum((v-mean)**2 for v in values)/len(values)),
            "histogram":{str(k):v for k,v in sorted(Counter(values).items())}}


def _transitions(stanzas, field):
    deltas = []
    total = 0
    for stanza in stanzas:
        for a,b in zip(stanza,stanza[1:]):
            total += 1
            x,y = a[field],b[field]
            if x is not None and y is not None:
                deltas.append(y-x)
    n = len(deltas)
    equal = sum(d==0 for d in deltas)
    return {"adjacent_pair_count":total,"eligible_pair_count":n,
            "unestimated_pair_count":total-n,"equal_count":equal,
            "increasing_count":sum(d>0 for d in deltas),
            "decreasing_count":sum(d<0 for d in deltas),
            "equal_fraction":equal/n if n else None,
            "mean_absolute_change":math.fsum(abs(d) for d in deltas)/n if n else None,
            "signed_change_histogram":{str(k):v for k,v in sorted(Counter(deltas).items())}}


def _summarize(stanzas):
    lines = [r for s in stanzas for r in s]
    keys = ("word_count","estimated_word_count","unestimated_word_count",
            "flagged_word_count","alternate_word_count",
            "primary_syllables_in_estimated_words","alternate_syllables_in_estimated_words")
    s = {k:sum(r[k] for r in lines) for k in keys}
    flags = Counter()
    for r in lines:
        flags.update(r["flags"])
    primary = [r["complete_primary_syllables"] for r in lines
               if r["complete_primary_syllables"] is not None]
    alternate = [r["complete_alternate_syllables"] for r in lines
                 if r["complete_alternate_syllables"] is not None]
    s.update({"lyric_line_count":len(lines),"stanza_count":len(stanzas),
              "complete_line_count":len(primary),"incomplete_line_count":len(lines)-len(primary),
              "complete_line_alternate_changed_count":sum(p!=a for p,a in zip(primary,alternate)),
              "estimated_word_fraction":s["estimated_word_count"]/s["word_count"] if s["word_count"] else None,
              "primary_complete_line_distribution":_stats(primary),
              "alternate_complete_line_distribution":_stats(alternate),
              "primary_transitions":_transitions(stanzas,"complete_primary_syllables"),
              "alternate_transitions":_transitions(stanzas,"complete_alternate_syllables"),
              "flags":dict(sorted(flags.items()))})
    if s["estimated_word_count"]+s["unestimated_word_count"]!=s["word_count"]:
        raise ValueError("inconsistent rhythm word accounting")
    return s


def _from_prepared(catalog, objects, *, include_lines=False):
    cache = {}
    all_stanzas = []
    records = []
    line_count = 0
    for digest,(data,expected) in sorted(objects.items()):
        stanzas = []
        for stanza in _rows(data):
            rows = []
            for number,words in stanza:
                line_count += 1
                if line_count>MAX_LINE_RECORDS:
                    raise ValueError("rhythm line budget exceeded")
                for word in words:
                    if word not in cache:
                        if len(cache)>=MAX_FORMS:
                            raise ValueError("rhythm form budget exceeded")
                        cache[word]=_estimate(word)
                rows.append(_line(number,words,cache))
            stanzas.append(rows)
        metrics = _summarize(stanzas)
        if metrics["word_count"]!=expected:
            raise ValueError("inconsistent rhythm source word count")
        record = {"record_id":"lyrics:"+digest,**metrics}
        if include_lines:
            record["line_metrics"]=[{"stanza_id":i,**row}
                                    for i,stanza in enumerate(stanzas,1) for row in stanza]
        records.append(record)
        all_stanzas.extend(stanzas)
    summary = _summarize(all_stanzas)
    if summary["word_count"]!=catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent rhythm corpus word count")
    summary.update({"unique_text_count":len(records),"distinct_word_forms":len(cache),
                    "syllabifier_call_count":sum(len(w)<=MAX_WORD_CHARS for w in cache)})
    return {
        "schema":"klone.local_lyric_written_rhythm.v1",
        "source_manifest_sha256":catalog["manifest_sha256"],
        "source_inventory":catalog["inventory"],
        "method":{"unit":"unique_exact_utf8_text","tokenizer":"V14.9 normalized words",
                  "syllable_method":"V12.2 written Finnish rule candidates",
                  "adjacency":"consecutive lyric lines within stanza and text",
                  "include_lines":include_lines,"max_forms":MAX_FORMS,
                  "max_word_chars":MAX_WORD_CHARS,"max_line_records":MAX_LINE_RECORDS},
        "summary":summary,"records":records,
        "limitations":[
            "Written syllable estimates only; no audio, BPM, beat alignment, performed stress, language identification or singing duration.",
            "Normalized tokens split hyphenated and apostrophe forms; results need not match V12.2 original tokenization.",
            "Known rule limitations include compound boundaries, loanwords and adjacent vowels; flags are incomplete cues.",
            "Alternate candidates are a specific rule variation, not confidence bounds or an exhaustive set.",
            "Complete line means all tokens have an estimate, not that estimates are correct.",
            "Incomplete line totals are excluded from complete distributions and transitions; no skipping across incomplete lines.",
            "Adjacent pairs never cross stanza, section or text boundaries. Repeated lines count as occurrences.",
            "Equal estimated syllable counts do not establish a poetic meter. Corpus distributions are line-weighted.",
            "No raw words, lyrics, metadata, network or source mutation. Hashes and positions are not anonymization."]}


def rhythm_study(manifest, *, include_lines=False):
    if type(include_lines) is not bool:
        raise ValueError("include_lines must be boolean")
    return _from_prepared(*_prepare(manifest),include_lines=include_lines)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--include-lines",action="store_true")
    a=p.parse_args(argv)
    try:
        raw=_json(rhythm_study(a.manifest,include_lines=a.include_lines))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("rhythm output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Written rhythm study failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
