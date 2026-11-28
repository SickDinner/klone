"""Compare two explicitly selected local lyrics without exposing their text."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json

from .local_lyric_input import read_lyric_input
from .local_art_lyrics_study import MAX_BYTES, MAX_LINES, MAX_LINE_CHARS, SECTION, _words

MAX_TOKENS = 32768
MAX_LCS_CELLS = 1000000


def _capture(path):
    data, lines = read_lyric_input(
        path,max_bytes=MAX_BYTES,max_lines=MAX_LINES,max_line_chars=MAX_LINE_CHARS,
        regular_file_message="expected regular local UTF-8 text file")
    rows = []
    tokens = []
    for line in lines:
        if SECTION.fullmatch(line.strip()):
            continue
        words = _words(line)
        if words:
            if len(tokens)+len(words)>MAX_TOKENS:
                raise ValueError("lyric similarity token limit exceeded")
            rows.append(tuple(words))
            tokens.extend(words)
    return {"sha256":hashlib.sha256(data).hexdigest(),"byte_count":len(data),
            "lyric_line_count":len(rows),"word_count":len(tokens)}, rows, tokens


def _overlap(a,b):
    shared = sum((a & b).values())
    na,nb = sum(a.values()),sum(b.values())
    union = na+nb-shared
    return {"first_count":na,"second_count":nb,"shared_count":shared,
            "union_count":union,
            "multiset_jaccard":shared/union if union else None,
            "first_coverage":shared/na if na else None,
            "second_coverage":shared/nb if nb else None}


def _trigrams(rows):
    return Counter(tuple(row[i:i+3]) for row in rows for i in range(len(row)-2))


def _line_lcs(a,b):
    if len(a)*len(b)>MAX_LCS_CELLS:
        return {"status":"cell_limit","shared_in_order_count":None,
                "first_coverage":None,"second_coverage":None}
    if len(b)>len(a):
        longer,shorter=b,a
    else:
        longer,shorter=a,b
    # Intern lines to integer IDs so DP cells do not compare long tuples.
    ids = {}
    def encode(rows):
        return [ids.setdefault(row,len(ids)) for row in rows]
    x,y=encode(longer),encode(shorter)
    prev=[0]*(len(y)+1)
    for i in x:
        cur=[0]
        for j,k in enumerate(y,1):
            cur.append(prev[j-1]+1 if i==k else max(prev[j],cur[-1]))
        prev=cur
    n=prev[-1]
    return {"status":"computed","shared_in_order_count":n,
            "first_coverage":n/len(a) if a else None,
            "second_coverage":n/len(b) if b else None}


def compare_lyrics(first,second):
    return _compare_captures(_capture(first), _capture(second))


def _compare_captures(first,second):
    a,ar,at=first
    b,br,bt=second
    same=a["sha256"]==b["sha256"]
    ac,bc=Counter(ar),Counter(br)
    words=_overlap(Counter(at),Counter(bt))
    lines=_overlap(ac,bc)
    phrases=_overlap(_trigrams(ar),_trigrams(br))
    if same:
        relation="identical_source_bytes"
    elif not at or not bt:
        relation="insufficient_lyric_content"
    elif ar==br:
        relation="identical_normalized_lines"
    elif at==bt:
        relation="identical_normalized_word_sequence"
    elif ac==bc:
        relation="same_normalized_lines_reordered"
    elif lines["shared_count"]:
        relation="shared_normalized_lines"
    elif phrases["shared_count"]:
        relation="shared_within_line_trigrams"
    else:
        relation="no_shared_lines_or_trigrams"
    return {
        "schema":"klone.local_lyric_similarity.v1",
        "first":a,"second":b,"same_source_bytes":same,
        "relation":relation,
        "overlap":{"words":words,"normalized_lines":lines,"within_line_trigrams":phrases},
        "line_order":_line_lcs(ar,br),
        "method":{"normalization":"existing_lexical_nfc_casefold_unicode_letters",
                  "recognized_section_headers_excluded":True,
                  "blank_and_nonword_lines_excluded":True,
                  "trigram_size":3,"trigrams_cross_lines":False,
                  "max_tokens_per_source":MAX_TOKENS,
                  "max_lcs_cells":MAX_LCS_CELLS},
        "limitations":[
            "Exact written matches only; not semantic equivalence, phonetic rhyme or authorship.",
            "Normalization ignores punctuation, digits, case, recognized headings and blank lines; raw hashes preserve byte distinctions.",
            "Overlap counts occurrences with multiplicity, not distinct types; empty denominators are undefined.",
            "Shared lines and phrases can occur by chance or convention; no calibrated duplicate threshold or inferred revision direction.",
            "Trigrams do not cross lines; relineation can change their overlap. Line LCS may be unavailable above the cell limit.",
            "Explicit bounded local files only; captures are not an atomic filesystem snapshot. No raw text, paths, external calls or persistent writes.",
        ],
    }


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("first")
    p.add_argument("second")
    a=p.parse_args(argv)
    try:
        r=compare_lyrics(a.first,a.second)
    except (OSError,ValueError) as exc:
        p.exit(2,"Lyric comparison failed: "+str(exc)+"\n")
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
