"""Bounded written Finnish poetry pattern research.

Rhyme candidates use written vowel-nucleus suffixes, not verified phonology.
Only explicitly selected local lyric text is analyzed; no raw words are exported.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import unicodedata

from .local_lyric_input import read_lyric_input

from .finnish_syllable_study import (
    MAX_BYTES, MAX_LINES, MAX_LINE_CHARS, SECTION, TOKEN, VOWELS,
    syllabify_word,
)

MAX_TOKENS = 8192
MAX_LINE_TOKENS = 128
MAX_EXAMPLES = 128
END_DISTANCE = 3


def _profile(word):
    word = unicodedata.normalize("NFC", word).lower()
    result = syllabify_word(word)
    syllables = result["candidate"]
    tails = []
    onset = None
    if syllables:
        onset = syllables[0][:next(i for i,c in enumerate(syllables[0]) if c in VOWELS)]
        for i in range(1, min(3, len(syllables)) + 1):
            tail = "".join(syllables[-i:])
            tails.append(tail[next(j for j,c in enumerate(tail) if c in VOWELS):])
    return word, result, tails, onset


def _pair(a,b):
    if not a[2] or not b[2]:
        return "unestimated"
    if a[0] == b[0]:
        return "identical_word"
    for n in range(min(len(a[2]),len(b[2])),0,-1):
        if a[2][n-1] == b[2][n-1]:
            # A single short open vowel is too weak for this candidate rule.
            if len(a[2][n-1]) < 2:
                continue
            return ("one_nucleus","two_nuclei","three_or_more_nuclei")[n-1]
    return "no_match"


def analyze_poetry(path):
    return _analyze_poetry(path)


def _analyze_poetry(path, *, on_candidate=None):
    """Optionally stream every candidate occurrence pair to a local consumer."""
    data, lines = read_lyric_input(
        path, max_bytes=MAX_BYTES, max_lines=MAX_LINES,
        max_line_chars=MAX_LINE_CHARS,
        regular_file_message="expected a regular local UTF-8 text file",
    )
    rows = []
    stanzas = []
    active = []
    total_tokens = 0
    internal = Counter()
    endings = Counter()
    examples = []
    onset_eligible = onset_matches = 0

    def count_pair(counter, a,b, scope, loc):
        label = _pair(a,b)
        counter[label] += 1
        if label in ("one_nucleus","two_nuclei","three_or_more_nuclei"):
            event = {"scope":scope,"positions":loc,"kind":label,
                     "either_word_flagged":bool(a[1]["flags"] or b[1]["flags"])}
            if len(examples)<MAX_EXAMPLES:
                examples.append(event)
            if on_candidate is not None:
                on_candidate(event)

    for number,line in enumerate(lines,1):
        words = [] if SECTION.fullmatch(line.strip()) else TOKEN.findall(unicodedata.normalize("NFC",line))
        if not words:
            if active:
                stanzas.append(active)
                active = []
            continue
        total_tokens += len(words)
        if total_tokens>MAX_TOKENS or len(words)>MAX_LINE_TOKENS:
            raise ValueError("poetry token limit exceeded")
        profiles = [_profile(w) for w in words]
        supported = [p for p in profiles if p[2]]
        count = sum(len(p[1]["candidate"]) for p in supported)
        alternative = sum(len(p[1]["alternate"] or p[1]["candidate"]) for p in supported)
        rows.append({"source_line":number,"word_count":len(words),
                     "unestimated_word_count":len(words)-len(supported),
                     "flagged_word_count":sum(bool(p[1]["flags"]) for p in profiles),
                     "primary_syllable_count":count if len(supported)==len(words) else None,
                     "alternate_syllable_count":alternative if len(supported)==len(words) else None})
        active.append((number,profiles[-1],len(words)))
        for i,a in enumerate(profiles):
            for j in range(i+1,len(profiles)):
                count_pair(internal,a,profiles[j],"within_line",[[number,i+1],[number,j+1]])
        for a,b in zip(profiles,profiles[1:]):
            if a[3] and b[3]:
                onset_eligible += 1
                onset_matches += a[0]!=b[0] and a[3]==b[3]
    if active:
        stanzas.append(active)
    for stanza in stanzas:
        for i,(line,a,index) in enumerate(stanza):
            for other,b,other_index in stanza[i+1:i+1+END_DISTANCE]:
                count_pair(endings,a,b,"line_end",[[line,index],[other,other_index]])

    counts = Counter(r["primary_syllable_count"] for r in rows if r["primary_syllable_count"] is not None)
    def tally(counter):
        labels = ("unestimated","identical_word","no_match","one_nucleus","two_nuclei","three_or_more_nuclei")
        return {"pair_count":sum(counter.values()),
                "counts":{k:counter[k] for k in labels},
                "distinct_word_candidates":sum(counter[k] for k in labels[3:])}
    return {
        "schema":"klone.finnish_poetry_patterns.v1",
        "source":{"sha256":hashlib.sha256(data).hexdigest(),"byte_count":len(data)},
        "structure":{"lyric_lines":len(rows),"stanzas":len(stanzas),"word_tokens":total_tokens,
                     "line_metrics":rows,
                     "primary_syllable_count_distribution":[{"syllables":k,"lines":v} for k,v in sorted(counts.items())],
                     "incomplete_line_count":len(rows)-sum(counts.values())},
        "within_line_pairs":tally(internal),
        "line_end_pairs":tally(endings),
        "adjacent_consonant_onsets":{"eligible_pairs":onset_eligible,"distinct_word_matches":onset_matches,
                                    "fraction":onset_matches/onset_eligible if onset_eligible else None},
        "candidate_examples":examples,
        "candidate_example_limit":MAX_EXAMPLES,
        "candidate_examples_truncated":internal["one_nucleus"]+internal["two_nuclei"]+internal["three_or_more_nuclei"]+
            endings["one_nucleus"]+endings["two_nuclei"]+endings["three_or_more_nuclei"]>len(examples),
        "limitations":[
            "Written primary syllable candidates from V12.2; not verified pronunciation, stress or meter.",
            "Exact suffix from final one, two or three estimated vowel nuclei, longest match counted once; single-character suffix excluded.",
            "Three_or_more_nuclei means at least three under this capped suffix rule; not a multiword rhyme detector.",
            "Within-line pairs include the final word; line-end pairs span up to three subsequent lyric lines in the same stanza.",
            "Identical supported word forms are counted separately; unestimated pairs take precedence.",
            "Only adjacent nonempty written consonant onsets are eligible for onset matching.",
            "Primary candidates may be incorrect for compounds, loanwords, morphology and sung syllables; flags are incomplete.",
            "Line syllable counts omit incomplete lines from the distribution; alternate counts are not uncertainty bounds.",
            "No quality ranking, raw text, filenames, network, persistent memory or production integration.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lyrics",type=Path)
    args = parser.parse_args(argv)
    try:
        result = analyze_poetry(args.lyrics)
    except (OSError,ValueError) as exc:
        parser.exit(2,"Poetry analysis failed: "+str(exc)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
