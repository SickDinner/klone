import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

from klone import local_suno_book_import as study
from klone.local_lyric_archive_import import _prepare_bytes


def para(style,body):
    return '<w:p><w:pPr><w:pStyle w:val="'+style+'"/></w:pPr>'+body+'</w:p>'


def run(text):
    return '<w:r><w:t xml:space="preserve">'+escape(text)+'</w:t></w:r>'


def link(i,label):
    return '<w:hyperlink r:id="r'+str(i)+'">'+run(label)+'</w:hyperlink>'


def heading(text):
    return para("Heading1",run(text))


class SunoBookImportV161(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.book=self.root/"book.docx"

    def write(self,body=None,targets=None):
        if body is None:
            body=(heading("Sisällysluettelo")+para("Indexlink",run("ignored"))+
                  heading("Song A")+para("Heading2",run("Tekstiversio 1"))+
                  para("Tracklink",link(1,"Song A")+link(2,"Julkaisu 2"))+
                  para("Lyrics",run("kivi ")+ '<w:r><w:br/></w:r>'+run("meri"))+
                  para("Lyrics","")+para("Lyrics",run(" tuuli"))+
                  para("Heading2",run("Tekstiversio 2"))+
                  para("Tracklink",link(3,"Other name"))+para("Lyrics",run("kivi meri"))+
                  heading("Samankaltaisia sanoituksia")+para("Indexlink",run("not lyrics"))+
                  heading("Julkaisut joiden sanoja ei saatu")+para("Tracklink",link(4,"Missing")))
        if targets is None:
            targets={i:"https://suno.com/song/00000000-0000-0000-0000-"+str(i).zfill(12)
                     for i in range(1,5)}
        rels='<Relationships xmlns="'+study.P[1:-1]+'">'+''.join(
            '<Relationship Id="r'+str(i)+'" Type="'+study.HYPERLINK+'" TargetMode="External" Target="'+
            escape(url)+'"/>' for i,url in targets.items())+'</Relationships>'
        doc='<w:document xmlns:w="'+study.W[1:-1]+'" xmlns:r="'+study.R[1:-1]+'"><w:body>'+body+'</w:body></w:document>'
        with zipfile.ZipFile(self.book,"w") as z:
            z.writestr("word/document.xml",doc)
            z.writestr("word/_rels/document.xml.rels",rels)
        return self.book

    def test_actual_structure(self):
        raw,r=study.convert_book(self.write())
        rows=json.loads(raw)["releases"]
        self.assertEqual(len(rows),4)
        self.assertEqual([x["status"] for x in rows],["partial"]*3+["missing"])
        self.assertEqual(rows[0]["lyrics"],"kivi \\nmeri\\n\\n tuuli".replace("\\n","\n"))
        self.assertEqual(rows[1]["lyrics"],rows[0]["lyrics"])
        self.assertEqual(rows[1]["title"],"Song A")
        self.assertEqual(rows[2]["title"],"Other name")
        self.assertIsNone(rows[3]["lyrics"])
        self.assertEqual(r["structure_counts"],{"song_heading_count":1,"variant_heading_count":2,
            "text_block_count":2,"placeholder_title_count":1})
        self.assertEqual(r["inventory"]["unique_text_count"],2)
        self.assertEqual(r["inventory"]["duplicate_text_references"],1)
        self.assertEqual(r["manifest_sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(_prepare_bytes(raw)[0]["inventory"],r["inventory"])

    def test_explicit_status(self):
        self.write()
        raw,r=study.convert_book(self.book,present_status="complete")
        self.assertEqual(r["inventory"]["status_counts"],{"complete":3,"partial":0,"missing":1})
        with self.assertRaises(ValueError):
            study.convert_book(self.book,present_status="missing")

    def test_replay_and_receipt_privacy(self):
        self.write()
        before=self.book.read_bytes()
        raw,r=study.convert_book(self.book)
        self.assertEqual((raw,r),study.convert_book(self.book))
        self.assertEqual(before,self.book.read_bytes())
        self.assertEqual(r["source_docx_sha256"],hashlib.sha256(before).hexdigest())
        for s in ("Song A","Other name","kivi","https://suno.com/",str(self.book)):
            self.assertNotIn(s,json.dumps(r))

    def test_duplicate_identity(self):
        self.write(targets={i:"https://suno.com/song/00000000-0000-0000-0000-000000000001"
                            for i in range(1,5)})
        with self.assertRaisesRegex(ValueError,"duplicate Suno"):
            study.convert_book(self.book)

    def test_no_external_link_resolution(self):
        self.write(targets={1:"https://example.org/song/1"})
        with self.assertRaisesRegex(ValueError,"explicit Suno"):
            study.convert_book(self.book)

    def test_unsupported_structure(self):
        for body in (heading("arbitrary document"),heading("Sisällysluettelo")+heading("Song")+
                     para("Lyrics",run("text")),heading("Sisällysluettelo")+heading("Song")+
                     para("Tracklink",link(1,"Title"))+para("Normal",run("unknown")),
                     heading("Sisällysluettelo")+heading("Song")+para("Tracklink",link(1,"Title"))):
            with self.subTest(body=body):
                self.write(body=body)
                with self.assertRaises(ValueError):
                    study.convert_book(self.book)

    def test_xml_and_zip_budgets(self):
        self.write()
        for key in ("MAX_DOCX_BYTES","MAX_XML_BYTES","MAX_PARAGRAPHS"):
            with patch.object(study,key,1),self.assertRaises(ValueError):
                study.convert_book(self.book)
        with zipfile.ZipFile(self.book,"w") as z:
            z.writestr("word/document.xml",'<!DOCTYPE x [<!ENTITY y "bad">]><x/>')
        with self.assertRaisesRegex(ValueError,"declarations"):
            study.convert_book(self.book)

    def test_no_overwrite(self):
        self.write()
        output=self.root/"manifest.json"
        output.write_bytes(b"existing")
        with self.assertRaises(SystemExit) as e:
            study.main([str(self.book),"--output",str(output)])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(output.read_bytes(),b"existing")

    def test_cli_preview_and_export(self):
        from io import StringIO
        self.write()
        output=self.root/"manifest.json"
        a,b=StringIO(),StringIO()
        with patch("sys.stdout",a):
            self.assertEqual(study.main([str(self.book)]),0)
        self.assertFalse(output.exists())
        with patch("sys.stdout",b):
            self.assertEqual(study.main([str(self.book),"--output",str(output)]),0)
        self.assertEqual(a.getvalue(),b.getvalue())
        self.assertEqual(output.read_bytes(),study.convert_book(self.book)[0])
        self.assertEqual(output.stat().st_mode & 0o777,0o600)

    def test_missing_link_relationship(self):
        self.write(targets={})
        with self.assertRaises(ValueError):
            study.convert_book(self.book)
