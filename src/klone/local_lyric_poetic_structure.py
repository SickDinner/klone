"""Read-only structural study of explicit local lyric manifests."""
from __future__ import annotations

import argparse
from collections import Counter
import json

from .local_art_lyrics_study import SECTION, _words
from .local_lyric_archive_import import _prepare, _json

MAX_BLOCKS = 100000
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
RELATIONS = ("identical", "reordered", "partial_overlap", "no_overlap")


def _repeat_groups(blocks):
    groups = {}
    for i, rows in enumerate(blocks, 1):
        if rows:
            groups.setdefault(tuple(rows), []).append(i)
    return [ids for ids in groups.values() if len(ids) > 1]


def _compare(a, b):
    left, right = Counter(a), Counter(b)
    shared = sum((left & right).values())
    union = len(a) + len(b) - shared
    relation = ("identical" if a == b else
                "reordered" if left == right else
                "partial_overlap" if shared else "no_overlap")
    return {"relation":relation, "shared_line_occurrences":shared,
            "line_multiset_jaccard":shared/union,
            "first_line_coverage":shared/len(a),
            "second_line_coverage":shared/len(b)}


def _parse(data, expected):
    sections, section_rows, stanzas, stanza_rows = [], [], [], []
    active = None
    stanza = None
    def new_section(kind, header=None, number=None):
        sections.append({"section_id":len(sections)+1,"kind":kind,
                         "header_line":header,"supplied_number":number,
                         "lyric_line_count":0,"word_count":0,
                         "first_lyric_line":None,"last_lyric_line":None,
                         "stanza_ids":[]})
        section_rows.append([])
        return len(sections)-1

    for line_no,line in enumerate(data.decode("utf-8-sig").splitlines(),1):
        stripped = line.strip()
        label = SECTION.fullmatch(stripped)
        if label:
            fields = stripped[1:-1].split()
            active = new_section(label.group(1).lower(),line_no,
                                 int(fields[1]) if len(fields)==2 else None)
            stanza = None
            continue
        words = tuple(_words(line))
        if not words:
            stanza = None
            continue
        if active is None:
            active = new_section("unlabeled")
        section = sections[active]
        if stanza is None:
            stanza = len(stanzas)
            stanzas.append({"stanza_id":stanza+1,"section_id":active+1,
                            "first_lyric_line":line_no,"last_lyric_line":line_no,
                            "lyric_line_count":0,"word_count":0})
            stanza_rows.append([])
            section["stanza_ids"].append(stanza+1)
        for row in (section, stanzas[stanza]):
            if row["first_lyric_line"] is None:
                row["first_lyric_line"] = line_no
            row["last_lyric_line"] = line_no
            row["lyric_line_count"] += 1
            row["word_count"] += len(words)
        section_rows[active].append(words)
        stanza_rows[stanza].append(words)
    word_count = sum(s["word_count"] for s in sections)
    if word_count != expected:
        raise ValueError("inconsistent structural token accounting")
    comparisons = []
    previous = {}
    for i,(section,rows) in enumerate(zip(sections,section_rows)):
        kind = section["kind"]
        if kind=="unlabeled" or not rows:
            continue
        if kind in previous:
            j = previous[kind]
            comparisons.append({"section_ids":[j+1,i+1],"kind":kind,
                                **_compare(section_rows[j],rows)})
        previous[kind] = i
    section_groups = _repeat_groups(section_rows)
    stanza_groups = _repeat_groups(stanza_rows)
    return {"word_count":word_count,"lyric_line_count":sum(len(r) for r in section_rows),
            "sections":sections,"stanzas":stanzas,
            "exact_section_groups":section_groups,"exact_stanza_groups":stanza_groups,
            "successive_same_kind_comparisons":comparisons}


def structure_study(manifest):
    return _from_prepared(*_prepare(manifest))


def _from_prepared(catalog, objects):
    records = []
    counts = Counter()
    kinds = Counter()
    relations = Counter()
    statuses = {}
    for row in catalog["releases"]:
        if row["record_id"] is not None:
            statuses.setdefault(row["record_id"],Counter())[row["status"]] += 1
    for digest,(data,expected) in sorted(objects.items()):
        record_id = "lyrics:"+digest
        r = _parse(data,expected)
        sections, stanzas = r["sections"], r["stanzas"]
        counts["section_count"] += len(sections)
        counts["stanza_count"] += len(stanzas)
        if counts["section_count"]+counts["stanza_count"] > MAX_BLOCKS:
            raise ValueError("structure block budget exceeded")
        counts["word_count"] += r["word_count"]
        counts["lyric_line_count"] += r["lyric_line_count"]
        counts["empty_explicit_section_count"] += sum(not s["lyric_line_count"] for s in sections)
        counts["explicit_section_count"] += sum(s["kind"]!="unlabeled" for s in sections)
        counts["unlabeled_word_count"] += sum(s["word_count"] for s in sections if s["kind"]=="unlabeled")
        counts["texts_with_explicit_headings"] += any(s["kind"]!="unlabeled" for s in sections)
        counts["exact_section_group_count"] += len(r["exact_section_groups"])
        counts["exact_stanza_group_count"] += len(r["exact_stanza_groups"])
        counts["repeated_section_occurrences"] += sum(len(g)-1 for g in r["exact_section_groups"])
        counts["repeated_stanza_occurrences"] += sum(len(g)-1 for g in r["exact_stanza_groups"])
        kinds.update(s["kind"] for s in sections)
        relations.update(c["relation"] for c in r["successive_same_kind_comparisons"])
        records.append({"record_id":record_id,"supplied_statuses":sorted(statuses[record_id]),
                        "release_reference_count":sum(statuses[record_id].values()),**r})
    if counts["word_count"]!=catalog["inventory"]["unique_word_tokens"]:
        raise ValueError("inconsistent corpus token accounting")
    keys = ("section_count","stanza_count","word_count","lyric_line_count",
            "empty_explicit_section_count","explicit_section_count","unlabeled_word_count",
            "texts_with_explicit_headings","exact_section_group_count","exact_stanza_group_count",
            "repeated_section_occurrences","repeated_stanza_occurrences")
    return {"schema":"klone.local_lyric_poetic_structure.v1",
            "source_manifest_sha256":catalog["manifest_sha256"],
            "source_inventory":catalog["inventory"],
            "method":{"unit":"unique_exact_utf8_text","normalization":"V14.9 written forms",
                      "heading_policy":"V11.4 recognized bracketed headers only",
                      "stanza_boundary":"non-word line or recognized heading",
                      "comparison_scope":"successive nonempty explicitly same-kind sections within text",
                      "max_blocks":MAX_BLOCKS},
            "summary":{**{k:counts[k] for k in keys},"unique_text_count":len(records),
                       "section_kind_counts":dict(sorted(kinds.items())),
                       "successive_same_kind_relation_counts":{k:relations[k] for k in RELATIONS}},
            "records":records,
            "limitations":[
                "Explicit headings are supplied labels, not inferred musical structure.",
                "Unrecognized headings are treated as ordinary written content under the existing tokenizer.",
                "Blank and other non-word lines break stanzas, not explicit sections.",
                "Exact groups compare ordered normalized lyric lines and ignore headings and stanza breaks for section equality.",
                "Empty sections are recorded but excluded from comparisons and repeat groups.",
                "Adjacent same-kind comparisons skip empty sections and do not imply chronological revisions.",
                "Overlap measures written line multiplicity, not semantic or musical similarity.",
                "No raw terms, paths or release metadata; hashes are not anonymization.",
                "No network, source mutation or automatic merging. Partial texts remain as supplied."]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    a = p.parse_args(argv)
    try:
        raw = _json(structure_study(a.manifest))
        if len(raw.encode("utf-8"))>MAX_OUTPUT_BYTES:
            raise ValueError("structure output byte budget exceeded")
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Poetic structure failed: "+str(exc)+"\n")
    print(raw,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
