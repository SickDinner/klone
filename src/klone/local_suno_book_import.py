"""Import the styled Sick Dinner lyric book without network or Office dependencies."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
import re
from pathlib import Path
import stat
import xml.etree.ElementTree as ET
import zipfile

from .local_lyric_archive_import import _prepare_bytes, _json, _write_new, MAX_RELEASES

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
P = "{http://schemas.openxmlformats.org/package/2006/relationships}"
HYPERLINK = R[1:-1]+"/hyperlink"
URL = re.compile(r"https://suno\.com/song/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
PLACEHOLDER = re.compile(r"Julkaisu [0-9]+")
VARIANT = re.compile(r"Tekstiversio [0-9]+")
MAX_DOCX_BYTES = 32*1024*1024
MAX_XML_BYTES = 16*1024*1024
MAX_PARAGRAPHS = 100000


def _xml(z,name):
    infos = [i for i in z.infolist() if i.filename==name]
    if len(infos)!=1 or infos[0].file_size>MAX_XML_BYTES:
        raise ValueError("missing, duplicate or oversized OOXML part")
    with z.open(infos[0]) as f:
        data=f.read(MAX_XML_BYTES+1)
    if len(data)>MAX_XML_BYTES or b"\x00" in data or re.search(br"<!\s*(DOCTYPE|ENTITY)",data,re.I):
        raise ValueError("unsupported XML encoding or declarations")
    return ET.fromstring(data)


def _text(element):
    result=[]
    for node in element.iter():
        if node.tag==W+"t":
            result.append(node.text or "")
        elif node.tag==W+"tab":
            result.append("\t")
        elif node.tag in (W+"br",W+"cr"):
            if node.get(W+"type","textWrapping")!="textWrapping":
                raise ValueError("unsupported break in lyric or label")
            result.append("\n")
    return "".join(result)


def _links(paragraph, relations):
    rows=[]
    for node in paragraph.findall(".//"+W+"hyperlink"):
        rid=node.get(R+"id")
        target=relations.get(rid,"")
        match=URL.fullmatch(target)
        if match is None:
            raise ValueError("track link must be an explicit Suno song UUID URL")
        label=_text(node)
        if not label.strip():
            raise ValueError("empty track label")
        rows.append((match.group(1).lower(),label))
    if not rows:
        raise ValueError("track paragraph without song link")
    return rows


def _parse(raw, present_status):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        document=_xml(z,"word/document.xml")
        rels=_xml(z,"word/_rels/document.xml.rels")
    if document.tag!=W+"document" or rels.tag!=P+"Relationships":
        raise ValueError("unexpected OOXML root")
    relations={}
    for node in rels:
        if node.tag!=P+"Relationship":
            raise ValueError("unexpected relationship element")
        rid=node.get("Id")
        if not rid or rid in relations:
            raise ValueError("duplicate or absent relationship identifier")
        relations[rid]=(node.get("Target","") if node.get("Type")==HYPERLINK
                         and node.get("TargetMode")=="External" else "")
    body=document.find(W+"body")
    if body is None or len(body)>MAX_PARAGRAPHS:
        raise ValueError("missing or oversized document body")
    state="front"
    group=None
    title=None
    releases=[]
    counts=Counter()
    seen=set()

    def append(links, lyrics, status, fallback):
        for rid,label in links:
            if rid in seen:
                raise ValueError("duplicate Suno song UUID")
            seen.add(rid)
            if len(seen)>MAX_RELEASES:
                raise ValueError("release budget exceeded")
            if PLACEHOLDER.fullmatch(label):
                counts["placeholder_title_count"]+=1
                if fallback is None:
                    raise ValueError("placeholder without group title")
                label=fallback
            releases.append({"source":"suno","release_id":rid,"title":label,
                             "status":status,"lyrics":lyrics})

    def flush():
        nonlocal group
        if group is None:
            return
        links,parts=group
        if not links or not parts:
            raise ValueError("incomplete styled lyric block")
        append(links,"\n".join(parts),present_status,title)
        counts["text_block_count"]+=1
        group=None

    for paragraph in body:
        if paragraph.tag==W+"sectPr":
            continue
        if paragraph.tag!=W+"p":
            raise ValueError("unsupported non-paragraph document body")
        style=paragraph.find(W+"pPr/"+W+"pStyle")
        style=style.get(W+"val") if style is not None else "Normal"
        if style=="Heading1":
            heading=_text(paragraph)
            flush()
            if heading=="Sisällysluettelo" and state=="front":
                state="index"
            elif heading=="Samankaltaisia sanoituksia" and state=="song":
                state="similar"
            elif heading=="Julkaisut joiden sanoja ei saatu" and state in ("song","similar"):
                state="missing"
            elif state in ("index","song"):
                title=heading
                group=([],[])
                state="song"
                counts["song_heading_count"]+=1
            else:
                raise ValueError("unexpected heading sequence")
        elif style=="Heading2" and state=="song":
            if not VARIANT.fullmatch(_text(paragraph)) or group is None:
                raise ValueError("unsupported variant heading")
            if group[0] or group[1]:
                flush()
                group=([],[])
            counts["variant_heading_count"]+=1
        elif style=="Tracklink":
            links=_links(paragraph,relations)
            if state=="song" and group is not None and not group[1]:
                group[0].extend(links)
            elif state=="missing":
                append(links,None,"missing",None)
            else:
                raise ValueError("track link outside expected block or after lyrics")
        elif style=="Lyrics":
            if state!="song" or group is None or not group[0]:
                raise ValueError("lyrics outside linked song block")
            group[1].append(_text(paragraph))
        elif (state=="front" and style in ("Title","Normal","Smallnote")
              or state in ("index","similar") and style in ("Indexlink","Normal")):
            if state=="index" and style=="Normal" and _text(paragraph).strip():
                raise ValueError("unexpected index text")
        elif style=="Normal" and not _text(paragraph).strip():
            continue
        else:
            raise ValueError("unsupported paragraph style or location")
    flush()
    if not counts["song_heading_count"] or state not in ("song","similar","missing"):
        raise ValueError("expected styled song archive")
    return releases,counts


def convert_book(path, *, present_status="partial"):
    if present_status not in ("partial","complete"):
        raise ValueError("explicit present status must be partial or complete")
    p=Path(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("expected regular DOCX file")
    with p.open("rb") as f:
        raw=f.read(MAX_DOCX_BYTES+1)
    if len(raw)>MAX_DOCX_BYTES:
        raise ValueError("DOCX byte budget exceeded")
    releases,counts=_parse(raw,present_status)
    manifest=_json({"schema":"klone.lyric_import.v1","releases":releases}).encode("utf-8")
    validated,_=_prepare_bytes(manifest)
    receipt={"schema":"klone.local_suno_book_import.v1",
             "source_docx_sha256":hashlib.sha256(raw).hexdigest(),
             "manifest_sha256":validated["manifest_sha256"],
             "inventory":validated["inventory"],
             "structure_counts":{k:counts[k] for k in ("song_heading_count","variant_heading_count",
                 "text_block_count","placeholder_title_count")},
             "present_status_policy":present_status,
             "limitations":[
                 "Only the explicit styled lyric-book layout is supported, not arbitrary Word documents.",
                 "Text is reconstructed from lyric paragraphs joined with LF; original Suno bytes are not verified.",
                 "Existing song UUID links are used offline and never opened.",
                 "Generic Julkaisu N link labels use the group heading as a fallback title; actual release titles are not inferred.",
                 "Account membership and completeness are not independently verified; default present status is partial.",
                 "Missing list entries remain null. No private workspace fetching or automatic merging.",
                 "Receipt omits text, titles and URLs; hashes are not anonymization. Manifest contains private local content."]}
    return manifest,receipt


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("book")
    p.add_argument("--output",help="explicit new manifest file; omit for summary-only preview")
    p.add_argument("--present-status",choices=("partial","complete"),default="partial")
    a=p.parse_args(argv)
    try:
        manifest,receipt=convert_book(a.book,present_status=a.present_status)
        if a.output is not None:
            _write_new(Path(a.output),manifest)
    except (OSError,ValueError,RecursionError,ET.ParseError,zipfile.BadZipFile) as exc:
        p.exit(2,"Suno book import failed: "+str(exc)+"\n")
    print(_json(receipt),end="")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
