"""Bounded written Finnish syllable candidates for local poetry research.

Rule-based orthographic estimates, not a pronunciation dictionary or a
line-breaking engine. No claim that the input language has been identified.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import stat
import unicodedata

from .local_art_lyrics_study import MAX_BYTES, MAX_LINES, MAX_LINE_CHARS, SECTION

VOWELS = frozenset("aeiouyäö")
DIPHTHONGS = frozenset("ai ei oi ui yi äi öi ey iy äy öy au eu iu ou ie uo yö".split())
INITIAL_ONLY = frozenset(("ie", "uo", "yö"))
ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyzäö")
TOKEN = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", re.UNICODE)
RULE_SOURCES = [
    "https://kielitoimistonohjepankki.fi/ohje/tavutus-yleisperiaatteet/",
    "https://kielitoimistonohjepankki.fi/ohje/tavutus-ensitavua-pidemmalla-rak-kaut-ta-vai-rak-ka-ut-ta/",
    "https://kielitoimistonohjepankki.fi/ohje/tavutus-sanan-alussa-seas-sa-vai-se-as-sa/",
]


def _candidate(word, split_later_uy=False):
    nuclei = []
    i = 0
    while i < len(word):
        if word[i] not in VOWELS:
            i += 1
            continue
        pair = word[i:i+2]
        join = len(pair) == 2 and (pair[0] == pair[1] or (
            pair in DIPHTHONGS and (not nuclei or pair not in INITIAL_ONLY)
            and not (nuclei and split_later_uy and pair[-1] in "uy")))
        end = i + (2 if join else 1)
        nuclei.append((i,end))
        i = end
    if not nuclei:
        return [], []
    boundaries = [0]
    for (_,end),(start,_) in zip(nuclei,nuclei[1:]):
        boundaries.append(start-1 if start > end else start)
    boundaries.append(len(word))
    return [word[a:b] for a,b in zip(boundaries,boundaries[1:])], nuclei


def syllabify_word(word):
    word = unicodedata.normalize("NFC",word).lower()
    if not word or any(c not in ALPHABET for c in word):
        return {"candidate":None,"alternate":None,"flags":["unsupported_word_form"]}
    candidate,nuclei = _candidate(word)
    if not candidate:
        return {"candidate":None,"alternate":None,"flags":["no_recognized_vowel"]}
    flags = set()
    if any(c in "bcdfgqwxz" for c in word):
        # Not a language detector: a cue that loan spelling may matter.
        flags.add("loan_or_special_spelling_possible")
    if re.search(r"[aeiouyäö]{3,}",word):
        flags.add("three_or_more_adjacent_vowels")
    if any(word[a:b] in DIPHTHONGS for a,b in nuclei):
        flags.add("diphthong_morphology_unchecked")
    if any(word[i:i+2] in INITIAL_ONLY for i in range(nuclei[0][1],len(word)-1)):
        flags.add("later_opening_diphthong_or_compound_possible")
    alternate,_ = _candidate(word,split_later_uy=True)
    if alternate != candidate:
        flags.add("later_u_y_boundary_variable")
    else:
        alternate = None
    return {"candidate":candidate,"alternate":alternate,"flags":sorted(flags)}


def analyze_syllables(path):
    path = Path(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("expected a regular local text file")
    with path.open("rb") as f:
        data = f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("text byte limit exceeded")
    lines = data.decode("utf-8-sig").splitlines()
    if len(lines)>MAX_LINES or any(len(line)>MAX_LINE_CHARS for line in lines):
        raise ValueError("text line limit exceeded")
    rows = []
    flags = Counter()
    for line_no,line in enumerate(lines,1):
        if SECTION.fullmatch(line.strip()):
            continue
        words = TOKEN.findall(unicodedata.normalize("NFC",line))
        if not words:
            continue
        estimates = [syllabify_word(w) for w in words]
        supported = [e for e in estimates if e["candidate"] is not None]
        local = Counter(flag for e in estimates for flag in e["flags"])
        flags.update(local)
        primary = sum(len(e["candidate"]) for e in supported)
        alternative = sum(len(e["alternate"] or e["candidate"]) for e in supported)
        rows.append({"source_line":line_no,"word_token_count":len(words),
                     "estimated_word_count":len(supported),
                     "unestimated_word_count":len(words)-len(supported),
                     "flagged_word_count":sum(bool(e["flags"]) for e in estimates),
                     "candidate_syllables_in_estimated_words":primary,
                     "alternate_syllables_in_estimated_words":alternative,
                     "complete_line_candidate_count":primary if len(supported)==len(words) else None,
                     "flags":dict(sorted(local.items()))})
    return {
        "schema":"klone.finnish_syllable_study.v1",
        "source":{"sha256":hashlib.sha256(data).hexdigest(),"byte_count":len(data)},
        "summary":{"lyric_line_count":len(rows),
                   "word_token_count":sum(r["word_token_count"] for r in rows),
                   "estimated_word_count":sum(r["estimated_word_count"] for r in rows),
                   "unestimated_word_count":sum(r["unestimated_word_count"] for r in rows),
                   "flagged_word_count":sum(r["flagged_word_count"] for r in rows),
                   "candidate_syllables_in_estimated_words":sum(r["candidate_syllables_in_estimated_words"] for r in rows),
                   "alternate_syllables_in_estimated_words":sum(r["alternate_syllables_in_estimated_words"] for r in rows),
                   "flags":dict(sorted(flags.items()))},
        "line_metrics":rows,
        "rule_sources":RULE_SOURCES,
        "limitations":[
            "Written Finnish rule candidates, not verified pronunciation or language identification.",
            "Long vowel pairs and recognized diphthongs grouped greedily; consonant boundary before final intervening consonant.",
            "ie, uo and yö treated as diphthongs only in the initial syllable; compound boundaries not inferred.",
            "Alternate candidate splits noninitial u/y-ending diphthongs; not an exhaustive enumeration or uncertainty interval.",
            "Morphological boundaries, dialect, loanwords, names and sung syllables require review; flags are incomplete cues.",
            "Unsupported tokens, including joined words with hyphen/apostrophe, remain unestimated. Digits are not word tokens.",
            "Partial line counts are not complete syllable totals; no phonological rhyme or quality score.",
            "No raw lyric text, word list, file path, network, persistent writes or production integration in the report.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lyrics",type=Path)
    args = parser.parse_args(argv)
    try:
        report = analyze_syllables(args.lyrics)
    except (OSError,ValueError) as exc:
        parser.exit(2,"Syllable study failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
