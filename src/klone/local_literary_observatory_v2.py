"""Static local literary research dashboard, with explicit optional linguistic inputs."""
from __future__ import annotations

import argparse
from html import escape

from .local_lyric_archive_import import _prepare
from .local_literary_observatory import _table, _evidence, _ranking
from .local_lyric_corpus_lexicon import _from_prepared as _lexicon
from .local_lyric_motifs import _from_prepared as _motifs
from .local_lyric_poetic_structure import _from_prepared as _structure
from .local_lyric_cooccurrence import _from_prepared as _cooccurrence
from .local_lyric_corpus_sensitivity import _from_prepared as _sensitivity
from .local_lyric_lemma_study import _dictionary, _from_prepared as _lemma
from .local_lyric_morphology import _from_prepared as _morphology
from .local_lyric_word_structure import _from_prepared as _word_structure
from .local_lyric_linguistic_validation import _read_reference, _evaluate

MAX_HTML_BYTES = 48 * 1024 * 1024
SECTIONS = (("coverage","Archive coverage"),("lexicon","Lexicon"),("motifs","Motifs"),
            ("structure","Poetic structure"),("cooccurrence","Cooccurrence"),
            ("sensitivity","Sensitivity"),("lemma","Supplied lemma mapping"),
            ("morphology","Native morphology"),("word-structure","Word structure"),
            ("validation","Reference validation"),("evidence","Evidence"))


def _check(report, catalog, ids):
    if (report["source_manifest_sha256"] != catalog["manifest_sha256"]
            or report["source_inventory"] != catalog["inventory"]):
        raise ValueError("inconsistent corpus evidence")
    if "records" in report:
        rows = report["records"]
        if [r["record_id"] for r in rows] != ids:
            raise ValueError("inconsistent corpus record identities")
        expected = {r["record_id"]:r["word_count"] for r in catalog["texts"]}
        if any("word_count" in r and r["word_count"] != expected[r["record_id"]] for r in rows):
            raise ValueError("inconsistent record token accounting")
    if "summary" in report:
        s = report["summary"]
        if ("word_count" in s and s["word_count"] != catalog["inventory"]["unique_word_tokens"]):
            raise ValueError("inconsistent corpus token accounting")
    if "leave_one_out_records" in report:
        if [r["omitted_record_id"] for r in report["leave_one_out_records"]] != ids:
            raise ValueError("inconsistent omission identities")
        if report["scenarios"]["all_unique"]["metrics"]["word_count"] != catalog["inventory"]["unique_word_tokens"]:
            raise ValueError("inconsistent sensitivity baseline")


def _metrics(values):
    return _table(("Measure","Value"),((k.replace("_"," "),v) for k,v in values.items()))


def _section(key, body):
    return '<section id="'+key+'"><h2>'+escape(dict(SECTIONS)[key])+"</h2>"+body+"</section>"


def build_observatory_v2(manifest, *, limit=20, include_terms=False,
                         dictionary=None, native=False, reference=None):
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid example limit")
    if type(include_terms) is not bool or type(native) is not bool:
        raise ValueError("invalid disclosure or native flag")
    if reference is not None and not native:
        raise ValueError("reference validation requires explicit native analysis")
    supplied = _dictionary(dictionary) if dictionary is not None else None
    ref = _read_reference(reference) if reference is not None else None
    catalog, objects = _prepare(manifest)
    ids = ["lyrics:"+d for d in sorted(objects)]
    inv = catalog["inventory"]
    if len(ids)!=inv["unique_text_count"]:
        raise ValueError("inconsistent source inventory")
    evidence = []
    sections = {}
    used_bytes = 0

    def add(key, label, report, *, corpus=True):
        nonlocal used_bytes
        if corpus:
            _check(report,catalog,ids)
        block = _evidence(label,report)
        used_bytes += len(block.encode("utf-8"))
        if used_bytes>MAX_HTML_BYTES:
            raise ValueError("observatory II HTML byte budget exceeded")
        evidence.append(block)

    sections["coverage"] = (
        "<p>Manifest SHA-256: <code>"+escape(catalog["manifest_sha256"])+"</code></p>"+
        _metrics({"releases":inv["release_count"],**inv["status_counts"],
                  "unique texts":inv["unique_text_count"],
                  "duplicate references":inv["duplicate_text_references"],
                  "word occurrences":inv["unique_word_tokens"]})+
        "<p>Written terms: "+("explicitly enabled" if include_terms else "hidden by default")+
        ". Exact-byte versions remain separate. Partial status is supplied, not verified.</p>")
    lex = _lexicon(catalog,objects,limit=limit,include_words=include_terms)
    add("lexicon","V14.9 Lexicon",lex)
    sections["lexicon"] = (_metrics(lex["summary"])+
        _ranking("Common forms",lex["common_form_examples"],"normalized_word","token_count")+
        _ranking("Collection-exclusive forms",lex["exclusive_form_examples"],"normalized_word","token_count"))
    del lex
    rows = []
    for size in (2,3,4,5):
        r = _motifs(catalog,objects,size=size,limit=limit,include_phrases=include_terms)
        add("motifs",f"V14.8 Motifs {size}",r)
        s = r["summary"]
        rows.append((size,s["total_motif_occurrences"],s["distinct_motif_count"],s["cross_text_motif_count"],
                     s["within_text_repeated_motif_count"]))
    sections["motifs"] = _table(("Words","Occurrences","Distinct","Cross-text","Within-text repeated"),rows)
    r = _structure(catalog,objects)
    add("structure","V15.4 Poetic structure",r)
    sections["structure"] = (_metrics(r["summary"])+
        _table(("Record ID","Words","Sections","Stanzas","Repeat groups"),
               ((x["record_id"],x["word_count"],len(x["sections"]),len(x["stanzas"]),
                 len(x["exact_section_groups"])) for x in r["records"])))
    del r
    rows = []
    for window in (1,2,3,4,5):
        r = _cooccurrence(catalog,objects,window=window,min_count=2,limit=limit,include_words=include_terms)
        add("cooccurrence",f"V15.5 Cooccurrence {window}",r)
        s = r["summary"]
        rows.append((window,s["position_pair_visits"],s["distinct_form_pair_occurrences"],
                     s["distinct_pair_types"],s["cross_text_pair_type_count"]))
    sections["cooccurrence"] = (_table(("Window","Visits","Retained pairs","Distinct pairs","Cross-text pairs"),rows)+
        "<p>PMI is descriptive and can favor rare events. Minimum example frequency: 2. Rankings are in evidence.</p>")
    r = _sensitivity(catalog,objects)
    add("sensitivity","V15.6 Sensitivity",r)
    sections["sensitivity"] = (
        _table(("Scenario","Units","Words","Forms","Entropy","MATTR-20"),
               ((name,x["analysis_unit_count"],x["metrics"]["word_count"],x["metrics"]["distinct_word_forms"],
                 x["metrics"]["entropy_bits"],x["metrics"]["mean_of_text_moving_ttr"]) for name,x in r["scenarios"].items()))+
        _table(("Omission metric","Defined","Undefined","Minimum","Maximum","Max absolute delta"),
               ((k,v["defined_count"],v["undefined_count"],v["minimum"],v["maximum"],v["max_absolute_delta"])
                for k,v in r["leave_one_out_ranges"].items())))
    del r
    sections["lemma"] = "<p>Not requested: no supplied dictionary.</p>"
    if supplied is not None:
        r = _lemma(catalog,objects,dictionary_sha=supplied[0],mapping=supplied[1],
                   limit=limit,include_terms=include_terms)
        add("lemma","V15.1 Supplied lemma mapping",r)
        sections["lemma"] = _metrics(r["summary"])
    sections["morphology"] = "<p>Not requested: native analysis is opt-in.</p>"
    sections["word-structure"] = "<p>Not requested: native analysis is opt-in.</p>"
    sections["validation"] = "<p>Not requested: no separate reference supplied.</p>"
    if native:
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
                r = _morphology(catalog,objects,analyze=engine.analyze,version=version,
                                limit=limit,include_terms=include_terms)
                add("morphology","V15.2 Native morphology",r)
                sections["morphology"] = (_metrics(r["summary"]["backend_token_counts"])+
                    "<p>Library version: "+escape(version)+". Dictionary bytes not verified. Candidate agreement is not accuracy.</p>")
                r = _word_structure(catalog,objects,analyze=engine.analyze,version=version,
                                    limit=limit,include_terms=include_terms)
                add("word-structure","V15.3 Word structure",r)
                sections["word-structure"] = _table(("Feature","Consensus","Ambiguous","Missing","Incomplete","Unsupported","No analysis","Unsupported length"),
                    ((field,*(x["token_counts"][k] for k in ("consensus","ambiguous","missing","incomplete","unsupported","no_analysis","unsupported_length")))
                     for field,x in r["summary"]["features"].items()))
                if ref is not None:
                    r = _evaluate(*ref,analyze=engine.analyze,version=version,include_terms=include_terms)
                    add("validation","V15.7 Reference validation",r,corpus=False)
                    sections["validation"] = (
                        "<p>Separate supplied form/lemma reference; not a representative accuracy estimate for this corpus.</p>"+
                        "<p>Reference SHA-256: <code>"+escape(ref[0])+"</code></p>"+
                        _metrics(r["summary"])+_metrics(r["summary"]["outcome_counts"]))
            finally:
                engine.terminate()
        except VoikkoException as exc:
            raise ValueError("native analysis failed; no fallback used") from exc
    sections["evidence"] = (
        "<p>"+str(len(evidence))+" complete underlying JSON reports. Canonical hashes identify report content, not anonymity or scientific certification.</p>"+
        "".join(evidence))
    doc = ('''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>KLONE V15.8 Literary Observatory II</title>
<style>body{background:#111827;color:#e5e7eb;font:16px system-ui,sans-serif;margin:0}
main{max-width:1200px;margin:auto;padding:1rem}h1,h2,h3{color:#f8fafc}
a,summary{color:#93c5fd}nav a{display:inline-block;margin:.4rem .8rem .4rem 0}
section{border-top:1px solid #475569;padding:1rem 0}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.55rem;border-bottom:1px solid #374151}
th{background:#1e293b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b1220;padding:.8rem}
code{overflow-wrap:anywhere}summary{cursor:pointer}</style></head><body><main>
<h1>KLONE V15.8 Literary Observatory II</h1>
<p>Local descriptive literary research. No aesthetic score, inferred authorship or contextual disambiguation.</p><nav aria-label="Report sections">'''+
        "".join('<a href="#'+key+'">'+escape(label)+'</a>' for key,label in SECTIONS)+
        "</nav>"+"".join(_section(key,sections[key]) for key,_ in SECTIONS)+
        "</main></body></html>\n")
    if len(doc.encode("utf-8"))>MAX_HTML_BYTES:
        raise ValueError("observatory II HTML byte budget exceeded")
    return doc


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--include-terms",action="store_true")
    p.add_argument("--dictionary")
    p.add_argument("--native",action="store_true")
    p.add_argument("--reference")
    a = p.parse_args(argv)
    try:
        doc = build_observatory_v2(a.manifest,limit=a.limit,include_terms=a.include_terms,
                                  dictionary=a.dictionary,native=a.native,reference=a.reference)
    except (OSError,ValueError,RecursionError) as exc:
        p.exit(2,"Literary observatory II failed: "+str(exc)+"\n")
    print(doc,end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
