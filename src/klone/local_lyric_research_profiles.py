"""Local per-text descriptive research profiles and explicit release index."""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_corpus_lexicon import _from_prepared as _lexicon
from .local_lyric_poetic_structure import _from_prepared as _structure
from .local_lyric_corpus_sensitivity import _from_prepared as _sensitivity
from .local_lyric_morphology import _from_prepared as _morphology
from .local_literary_observatory_v2 import _check
from .local_literary_observatory import _digest

MAX_OUTPUT_BYTES = 32 * 1024 * 1024


def _assemble(catalog, objects, *, include_metadata, analyze=None, version=None):
    ids = ["lyrics:"+d for d in sorted(objects)]
    reports = {
        "lexicon": _lexicon(catalog, objects, limit=1, include_words=False),
        "structure": _structure(catalog, objects),
        "sensitivity": _sensitivity(catalog, objects),
    }
    if analyze is not None:
        reports["morphology"] = _morphology(
            catalog, objects, analyze=analyze, version=version,
            limit=1, include_terms=False)
    for report in reports.values():
        _check(report, catalog, ids)
    references = {rid: [] for rid in ids}
    release_index = []
    for release in catalog["releases"]:
        rid = release["record_id"]
        row = {k: release[k] for k in ("selection_index", "status", "record_id")}
        if include_metadata:
            row.update({k: release[k] for k in ("source", "release_id", "title")})
        release_index.append(row)
        if rid is not None:
            references[rid].append(row)
    rows = []
    for i, rid in enumerate(ids):
        lex = dict(reports["lexicon"]["records"][i])
        lex.pop("record_id")
        structure = reports["structure"]["records"][i]
        omission = reports["sensitivity"]["leave_one_out_records"][i]
        status = Counter(x["status"] for x in references[rid])
        if (not references[rid] or omission["omitted_word_count"] != lex["word_count"]
                or structure["release_reference_count"] != len(references[rid])
                or structure["supplied_statuses"] != sorted(status)
                or omission["release_reference_count"] != len(references[rid])
                or omission["supplied_statuses"] != sorted(status)):
            raise ValueError("inconsistent profile accounting")
        sections = structure["sections"]
        if sum(x["word_count"] for x in sections) != lex["word_count"]:
            raise ValueError("inconsistent section token accounting")
        if sum(x["word_count"] for x in structure["stanzas"]) != lex["word_count"]:
            raise ValueError("inconsistent stanza token accounting")
        row = {
            "record_id": rid,
            "release_selection_indices": [x["selection_index"] for x in references[rid]],
            "release_status_counts": dict(sorted(status.items())),
            "lexicon": lex,
            "structure": {
                "lyric_line_count": structure["lyric_line_count"],
                "section_count": len(sections),
                "stanza_count": len(structure["stanzas"]),
                "explicit_section_count": sum(x["kind"] != "unlabeled" for x in sections),
                "unlabeled_word_count": sum(x["word_count"] for x in sections if x["kind"] == "unlabeled"),
                "section_kind_counts": dict(sorted(Counter(x["kind"] for x in sections).items())),
                "exact_section_group_count": len(structure["exact_section_groups"]),
                "exact_stanza_group_count": len(structure["exact_stanza_groups"]),
                "successive_same_kind_relation_counts": dict(sorted(Counter(
                    x["relation"] for x in structure["successive_same_kind_comparisons"]).items())),
            },
            "omission_delta": omission["delta_from_all_unique"],
            "morphology": None,
        }
        if analyze is not None:
            morph = dict(reports["morphology"]["records"][i])
            morph.pop("record_id")
            if (sum(morph["backend_token_counts"].values()) != lex["word_count"]
                    or sum(morph["backend_form_counts"].values()) != lex["distinct_word_forms"]):
                raise ValueError("inconsistent morphology accounting")
            row["morphology"] = morph
        rows.append(row)
    inv = catalog["inventory"]
    if (len(rows) != inv["unique_text_count"]
            or len(release_index) != inv["release_count"]
            or sum(len(x["release_selection_indices"]) for x in rows) != inv["present_release_count"]
            or sum(x["lexicon"]["word_count"] for x in rows) != inv["unique_word_tokens"]):
        raise ValueError("inconsistent corpus profile accounting")
    return {
        "schema": "klone.local_lyric_research_profiles.v1",
        "source_manifest_sha256": catalog["manifest_sha256"],
        "source_inventory": inv,
        "method": {"unit": "unique_exact_utf8_text", "include_metadata": include_metadata,
                   "native": analyze is not None, "terms_disclosed": False,
                   "source_report_example_limit": 1},
        "source_report_digests": {k: _digest(v) for k, v in reports.items()},
        "backend": reports["morphology"]["backend"] if analyze is not None else None,
        "profiles": rows, "release_index": release_index,
        "limitations": [
            "Descriptive written-text measures only; no aesthetic, psychological or authorship scores.",
            "Release status and metadata are supplied, not independently verified.",
            "Exact-byte text duplicates share profiles; differing versions remain separate.",
            "Missing lyrics appear in the release index with null record identity, not as zero-length profiles.",
            "Omission deltas are changes to the whole corpus, not scores of individual texts.",
            "Native candidate agreement is not contextual accuracy or proof of language identity.",
            "Metadata is opt-in; no lyric strings or example terms are emitted. Metadata and hashes are not anonymization.",
            "Canonical digests identify in-process source reports; no network or source mutation.",
        ],
    }


def research_profiles(manifest, *, native=False, include_metadata=False):
    if type(native) is not bool or type(include_metadata) is not bool:
        raise ValueError("flags must be boolean")
    catalog, objects = _prepare(manifest)
    if not native:
        return _assemble(catalog, objects, include_metadata=include_metadata)
    try:
        from libvoikko import Voikko, VoikkoException
    except ImportError as exc:
        raise ValueError("optional libvoikko unavailable; no fallback used") from exc
    try:
        version = Voikko.getVersion()
        if not isinstance(version, str) or not version or len(version) > 128:
            raise ValueError("invalid backend version")
        engine = Voikko("fi")
        try:
            return _assemble(catalog, objects, include_metadata=include_metadata,
                             analyze=engine.analyze, version=version)
        finally:
            engine.terminate()
    except VoikkoException as exc:
        raise ValueError("native morphology failed; no fallback used") from exc


def render_profiles(report):
    # Render trusted in-process reports only. No script or external assets.
    def cell(x):
        return "<td>"+escape("—" if x is None else str(x))+"</td>"
    def table(headers, rows):
        return ("<div class='scroll'><table><thead><tr>"+
                "".join("<th>"+escape(x)+"</th>" for x in headers)+
                "</tr></thead><tbody>"+
                "".join("<tr>"+"".join(cell(v) for v in row)+"</tr>" for row in rows)+
                "</tbody></table></div>")
    names = {}
    for release in report["release_index"]:
        if release["record_id"] is not None and "title" in release:
            names.setdefault(release["record_id"], []).append(release["title"])
    profile_rows = []
    for row in report["profiles"]:
        l, s, m = row["lexicon"], row["structure"], row["morphology"]
        profile_rows.append((row["record_id"], " / ".join(dict.fromkeys(names.get(row["record_id"], []))),
            len(row["release_selection_indices"]), l["word_count"], l["distinct_word_forms"],
            l["moving_ttr"]["mean_type_token_ratio"], s["lyric_line_count"], s["section_count"],
            l["collection_exclusive_form_count"], m["single_candidate_token_fraction"] if m else None,
            row["omission_delta"]["entropy_bits"]))
    release_rows = [(x["selection_index"], x.get("title"), x["status"], x["record_id"])
                    for x in report["release_index"]]
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KLONE V16.2 Lyric Research Profiles</title><style>
body{font:16px system-ui,sans-serif;background:#111827;color:#e5e7eb;margin:1rem}
a{color:#93c5fd}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #475569;padding:.5rem;text-align:left;overflow-wrap:anywhere}
th{background:#1e293b}td:first-child{max-width:16rem}code{overflow-wrap:anywhere}
</style></head><body><h1>KLONE V16.2 Lyric Research Profiles</h1>
<p>Descriptive measures, not quality rankings. Metadata is optional. Missing values are not zero.</p>
<nav><a href="#profiles">Text profiles</a> · <a href="#releases">Release index</a></nav>
<p>Manifest SHA-256: <code>"""+escape(report["source_manifest_sha256"])+"</code></p>"+
        "<h2 id='profiles'>Text profiles</h2>"+
        table(("Text ID","Titles","Releases","Words","Forms","MATTR-20","Lines","Sections",
               "Exclusive forms","Single candidate fraction","Omission entropy delta"), profile_rows)+
        "<h2 id='releases'>Release index</h2>"+
        table(("Selection","Title","Status","Text ID"), release_rows)+"</body></html>\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--native", action="store_true")
    p.add_argument("--include-metadata", action="store_true")
    p.add_argument("--html", action="store_true")
    a = p.parse_args(argv)
    try:
        report = research_profiles(a.manifest, native=a.native, include_metadata=a.include_metadata)
        raw = render_profiles(report) if a.html else _json(report)
        if len(raw.encode("utf-8")) > MAX_OUTPUT_BYTES:
            raise ValueError("profile output byte budget exceeded")
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Lyric research profiles failed: "+str(exc)+"\n")
    print(raw, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
