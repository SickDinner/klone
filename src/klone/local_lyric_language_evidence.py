"""Written script-name evidence and supplied language labels, not language detection."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import stat
import unicodedata

from .local_lyric_archive_import import _prepare, _unique_keys, _json
from .local_lyric_word_relations import _rows

MAX_ANNOTATION_BYTES=16*1024*1024
MAX_SPANS=100000
MAX_OUTPUT_BYTES=32*1024*1024
LABEL=re.compile(r"[a-z]{2,3}")
PREFIXES=("LATIN","CYRILLIC","GREEK","ARABIC","HEBREW","DEVANAGARI",
          "HIRAGANA","KATAKANA","HANGUL","THAI","ARMENIAN","GEORGIAN")
SCOPES=("within_line","adjacent_line_boundary")


def _script(word):
    groups=set()
    for ch in word:
        name=unicodedata.name(ch,"")
        group=name.split(" ",1)[0]
        if name.startswith(("CJK UNIFIED IDEOGRAPH","CJK COMPATIBILITY IDEOGRAPH")):
            group="HAN"
        elif group not in PREFIXES:
            group="OTHER"
        groups.add(group.lower())
    return next(iter(groups)) if len(groups)==1 else "mixed_name_groups"


def _annotations(path, manifest_sha):
    if path is None:
        return {},None,0
    p=Path(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("expected regular annotation file")
    with p.open("rb") as f:
        raw=f.read(MAX_ANNOTATION_BYTES+1)
    if len(raw)>MAX_ANNOTATION_BYTES:
        raise ValueError("annotation byte budget exceeded")
    data=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_keys)
    if (not isinstance(data,dict)
            or set(data)!={"schema","source_manifest_sha256","spans"}
            or data["schema"]!="klone.lyric_language_annotations.v1"
            or data["source_manifest_sha256"]!=manifest_sha):
        raise ValueError("annotation schema or manifest mismatch")
    spans=data["spans"]
    if not isinstance(spans,list) or len(spans)>MAX_SPANS:
        raise ValueError("annotation span budget or type invalid")
    grouped=defaultdict(lambda:defaultdict(list))
    for row in spans:
        if not isinstance(row,dict) or set(row)!={"record_id","source_line","first_token","last_token","language"}:
            raise ValueError("invalid annotation fields")
        rid,line,first,last,label=(row[k] for k in
            ("record_id","source_line","first_token","last_token","language"))
        if (not isinstance(rid,str) or not re.fullmatch(r"lyrics:[0-9a-f]{64}",rid)
                or any(type(x) is not int or x<1 for x in (line,first,last))
                or first>last or not isinstance(label,str) or not LABEL.fullmatch(label)
                or label in ("und","mul","zxx")):
            raise ValueError("invalid annotation identity, position or label")
        grouped[rid][line].append((first,last,label))
    return grouped,hashlib.sha256(raw).hexdigest(),len(spans)


def _blank():
    return {"pair_count":0,"both_labeled":0,"same_label":0,"changed_label":0,
            "unresolved":0,"matrix":Counter()}


def _visit(t,a,b):
    t["pair_count"]+=1
    if a is None or b is None:
        t["unresolved"]+=1
        return
    t["both_labeled"]+=1
    t["same_label" if a==b else "changed_label"]+=1
    t["matrix"][a,b]+=1


def _merge(target,source):
    for k in target:
        if k=="matrix":
            target[k].update(source[k])
        else:
            target[k]+=source[k]


def _finish(t):
    if (t["pair_count"]!=t["both_labeled"]+t["unresolved"]
            or t["both_labeled"]!=t["same_label"]+t["changed_label"]
            or sum(t["matrix"].values())!=t["both_labeled"]):
        raise ValueError("inconsistent language transition accounting")
    return {**t,"matrix":[{"from":a,"to":b,"count":n}
                            for (a,b),n in sorted(t["matrix"].items())],
            "change_fraction_among_labeled":t["changed_label"]/t["both_labeled"]
                 if t["both_labeled"] else None}


def _from_prepared(catalog,objects,*,annotations=None):
    grouped,sha,span_count=_annotations(annotations,catalog["manifest_sha256"])
    ids={"lyrics:"+d for d in objects}
    if set(grouped)-ids:
        raise ValueError("annotation refers to unknown text")
    total_scripts=Counter()
    total_labels=Counter()
    total_trans={k:_blank() for k in SCOPES}
    records=[]
    for digest,(data,expected) in sorted(objects.items()):
        rid="lyrics:"+digest
        pending=dict(grouped.get(rid,{}))
        scripts=Counter()
        labels=Counter()
        transitions={k:_blank() for k in SCOPES}
        lines=stanza_count=labeled_lines=mixed_label_lines=0
        for stanza in _rows(data):
            stanza_count+=1
            prev=None
            for line,words in stanza:
                lines+=1
                scripts.update(_script(w) for w in words)
                tags=[None]*len(words)
                end=0
                for first,last,label in sorted(pending.pop(line,[])):
                    if first<=end or last>len(words):
                        raise ValueError("overlapping or out-of-range annotation")
                    tags[first-1:last]=[label]*(last-first+1)
                    end=last
                labels.update(t if t is not None else "unlabeled" for t in tags)
                seen={t for t in tags if t is not None}
                labeled_lines+=bool(seen)
                mixed_label_lines+=len(seen)>1
                for a,b in zip(tags,tags[1:]):
                    _visit(transitions["within_line"],a,b)
                if prev is not None:
                    _visit(transitions["adjacent_line_boundary"],prev[0],tags[0])
                prev=(tags[-1],)
        if pending:
            raise ValueError("annotation refers to non-lyric or absent line")
        if sum(scripts.values())!=expected or sum(labels.values())!=expected:
            raise ValueError("inconsistent language token accounting")
        total_scripts.update(scripts)
        total_labels.update(labels)
        for k in SCOPES:
            _merge(total_trans[k],transitions[k])
        records.append({"record_id":rid,"word_count":expected,"lyric_line_count":lines,
                        "stanza_count":stanza_count,"lines_with_supplied_labels":labeled_lines,
                        "lines_with_multiple_supplied_labels":mixed_label_lines,
                        "script_name_group_counts":dict(sorted(scripts.items())),
                        "supplied_label_counts":dict(sorted(labels.items())),
                        "transitions":{k:_finish(v) for k,v in transitions.items()}})
    n=catalog["inventory"]["unique_word_tokens"]
    if sum(total_scripts.values())!=n or sum(total_labels.values())!=n:
        raise ValueError("inconsistent language corpus accounting")
    labeled=n-total_labels["unlabeled"]
    return {"schema":"klone.local_lyric_language_evidence.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_inventory":catalog["inventory"],"source_annotation_sha256":sha,
            "method":{"annotation_span_count":span_count,"annotation_positions":"one-based physical line and inclusive normalized token positions",
                      "label_origin":"explicit supplied labels only",
                      "automatic_language_detection":False,
                      "unicode_database_version":unicodedata.unidata_version,
                      "script_method":"Unicode name prefix heuristic, not Unicode Script property",
                      "transition_scopes":list(SCOPES)},
            "summary":{"unique_text_count":len(records),"word_count":n,
                       "lyric_line_count":sum(r["lyric_line_count"] for r in records),
                       "stanza_count":sum(r["stanza_count"] for r in records),
                       "labeled_word_count":labeled,"unlabeled_word_count":n-labeled,
                       "labeled_word_fraction":labeled/n if n else None,
                       "lines_with_supplied_labels":sum(r["lines_with_supplied_labels"] for r in records),
                       "lines_with_multiple_supplied_labels":sum(r["lines_with_multiple_supplied_labels"] for r in records),
                       "script_name_group_counts":dict(sorted(total_scripts.items())),
                       "supplied_label_counts":dict(sorted(total_labels.items())),
                       "transitions":{k:_finish(v) for k,v in total_trans.items()}},
            "records":records,"limitations":[
                "Script-name groups are heuristic orthographic observations, not languages or ethnicity.",
                "Latin script alone cannot distinguish Finnish, Swedish, English or other languages.",
                "Labels use syntactically bounded two or three lowercase letters; linguistic validity and correctness are not verified.",
                "Normalized tokenizer can split punctuation and combining marks; positions refer to its tokens, not raw offsets.",
                "Missing labels remain unlabeled; no inference across gaps or stanza boundaries.",
                "Changed supplied labels are annotation transitions, not independently verified code switching.",
                "No raw words, titles, network access, external model or source mutation."]}


def language_evidence(manifest,*,annotations=None):
    return _from_prepared(*_prepare(manifest),annotations=annotations)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--annotations")
    a=p.parse_args(argv)
    try:
        raw=_json(language_evidence(a.manifest,annotations=a.annotations))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("language evidence output budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Language evidence failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
