"""Static local literary observatory; no external resources or source writes."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json

from .local_lyric_archive_import import _prepare, _json
from .local_lyric_corpus_lexicon import _from_prepared as _lexicon
from .local_lyric_motifs import _from_prepared as _motifs

MAX_HTML_BYTES = 16 * 1024 * 1024
SIZES = (2, 3, 4, 5)


def _digest(report):
    return hashlib.sha256(json.dumps(report, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _fmt(value):
    if value is None:
        return "Not defined"
    if isinstance(value, float):
        return format(value, ".6g")
    return escape(str(value))


def _table(headers, rows):
    return ("<div class=\"scroll\"><table><thead><tr>" +
            "".join("<th scope=\"col\">"+escape(h)+"</th>" for h in headers) +
            "</tr></thead><tbody>" +
            "".join("<tr>"+"".join("<td>"+_fmt(v)+"</td>" for v in row)+"</tr>"
                    for row in rows) + "</tbody></table></div>")


def _evidence(label, report):
    return ("<details><summary>"+escape(label)+" — complete JSON evidence</summary>"
            "<p>Canonical SHA-256: <code>"+_digest(report)+"</code></p><pre>"+
            escape(_json(report))+"</pre></details>")


def _ranking(label, rows, term_key, count_key):
    return ("<h3>"+escape(label)+"</h3>"+
            _table(("Rank", "Written term (opt-in)", "Occurrences", "Texts"),
                   ((r["rank"], r.get(term_key, "Hidden"), r[count_key],
                     r["text_support_count"]) for r in rows)))


def build_observatory(manifest, *, limit=20, include_terms=False):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("example limit must be an integer from 1 to 100")
    if type(include_terms) is not bool:
        raise ValueError("include_terms must be boolean")
    catalog, objects = _prepare(manifest)
    lex = _lexicon(catalog, objects, limit=limit, include_words=include_terms)
    motifs = [_motifs(catalog, objects, size=n, limit=limit,
                      include_phrases=include_terms) for n in SIZES]
    inv = catalog["inventory"]
    if any(r["source_manifest_sha256"] != catalog["manifest_sha256"]
           or r["source_inventory"] != inv for r in [lex, *motifs]):
        raise ValueError("inconsistent source evidence")
    ids = [r["record_id"] for r in lex["records"]]
    if (len(ids) != inv["unique_text_count"] or len(set(ids)) != len(ids)
            or any([r["record_id"] for r in m["records"]] != ids for m in motifs)
            or lex["summary"]["word_count"] != inv["unique_word_tokens"]):
        raise ValueError("inconsistent text accounting")
    s = lex["summary"]
    parts = ['''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KLONE V15.0 Literary Observatory</title>
<style>
body{background:#111827;color:#e5e7eb;font:16px system-ui,sans-serif;margin:0}
main{max-width:1100px;margin:auto;padding:1rem}h1,h2,h3{color:#f8fafc}
a{color:#93c5fd}nav a{display:inline-block;margin:.4rem .8rem .4rem 0}
section{border-top:1px solid #475569;padding:1rem 0}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:.55rem;border-bottom:1px solid #374151}
th{background:#1e293b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b1220;padding:.8rem}
code{overflow-wrap:anywhere}summary{cursor:pointer;color:#93c5fd}
</style></head><body><main>
<h1>KLONE V15.0 Literary Observatory</h1>
<p>Descriptive local lyric research. No aesthetic score or inferred authorship.</p>
<nav aria-label="Report sections"><a href="#coverage">Coverage</a><a href="#lexicon">Lexicon</a>
<a href="#motifs">Motifs</a><a href="#texts">Text profiles</a><a href="#evidence">Evidence</a></nav>
<section id="coverage"><h2>Archive coverage</h2>''',
             "<p>Manifest SHA-256: <code>"+escape(catalog["manifest_sha256"])+"</code></p>",
             _table(("Measure","Count"), [
                 ("Releases",inv["release_count"]),
                 *[(k.capitalize(),v) for k,v in inv["status_counts"].items()],
                 ("Unique exact-byte texts",inv["unique_text_count"]),
                 ("Duplicate text references",inv["duplicate_text_references"]),
                 ("Word occurrences",inv["unique_word_tokens"])]),
             "<p>Release titles, identities and raw lyrics are not embedded. Written terms: "+
             ("explicitly enabled" if include_terms else "hidden by default")+
             ". Hash identifiers are not anonymization.</p></section>",
             '<section id="lexicon"><h2>Corpus lexicon</h2>',
             _table(("Measure","Value"), [(k.replace("_"," "),v) for k,v in s.items()]),
             _ranking("Common written forms",lex["common_form_examples"],"normalized_word","token_count"),
             _ranking("Collection-exclusive forms",lex["exclusive_form_examples"],"normalized_word","token_count"),
             '</section><section id="motifs"><h2>Multiscale motifs</h2>',
             _table(("Words per motif","Occurrences","Distinct","Cross-text","Within-text repeated","Both"),
                    ((n,m["summary"]["total_motif_occurrences"],m["summary"]["distinct_motif_count"],
                      m["summary"]["cross_text_motif_count"],m["summary"]["within_text_repeated_motif_count"],
                      m["summary"]["both_motif_count"]) for n,m in zip(SIZES,motifs)))]
    for n,m in zip(SIZES,motifs):
        parts += [f"<h3>{n}-word motifs</h3>",
                  _ranking("Cross-text examples",m["cross_text_examples"],"normalized_phrase","occurrence_count"),
                  _ranking("Within-text examples",m["within_text_examples"],"normalized_phrase","occurrence_count")]
    status = {r["record_id"]:r for r in motifs[0]["records"]}
    parts += ['</section><section id="texts"><h2>Text profiles</h2>',
              "<p>Rows are ordered by exact-byte identifier, not quality or chronology.</p>",
              _table(("Record ID","Supplied statuses","Release references","Words","Forms","TTR","MATTR-20","Entropy bits","Exclusive forms"),
                     ((r["record_id"],", ".join(status[r["record_id"]]["supplied_statuses"]),
                       status[r["record_id"]]["release_reference_count"],r["word_count"],
                       r["distinct_word_forms"],r["type_token_ratio"],
                       r["moving_ttr"]["mean_type_token_ratio"],r["entropy_bits"],
                       r["collection_exclusive_form_count"]) for r in lex["records"])),
              '</section><section id="evidence"><h2>Research evidence</h2>',
              "<p>Five complete underlying reports from one captured manifest. "
              "Separate report limits still apply; example lists are bounded. "
              "Partial lyrics and distinct byte versions remain included. "
              "No network analysis, semantic interpretation or external reference corpus in this report.</p>",
              _evidence("Corpus lexicon",lex)]
    parts.extend(_evidence(f"{n}-word motifs",m) for n,m in zip(SIZES,motifs))
    parts.append("</section></main></body></html>\n")
    doc = "".join(parts)
    if len(doc.encode("utf-8")) > MAX_HTML_BYTES:
        raise ValueError("observatory HTML byte budget exceeded")
    return doc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--include-terms", action="store_true")
    a = p.parse_args(argv)
    try:
        doc = build_observatory(a.manifest, limit=a.limit, include_terms=a.include_terms)
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Literary observatory failed: "+str(exc)+"\n")
    print(doc, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
