import json
import re
import subprocess
import sys
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from klone.local_lyric_atlas import build_atlas, render_atlas
from klone.local_lyric_relationship_network import relationship_network, _digest


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.hrefs=[]
        self.tags=[]

    def handle_starttag(self,tag,attrs):
        self.tags.append(tag)
        attrs=dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


class LocalLyricAtlasV146(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def make(self,name,content):
        p=self.root/name
        p.write_text(content,encoding="utf-8")
        return p

    def sample(self):
        return [self.make("a","kivi meri"),
                self.make("b","kivi meri\ntuuli yö"),
                self.make("c","tuuli yö"),
                self.make("d","aurinko"),
                self.make("e","[Instrumental]")]

    def payload(self,doc):
        return json.loads(unescape(re.search(r"<pre>(.*?)</pre>",doc,re.S).group(1)))

    def test_evidence_preserved(self):
        paths=self.sample()
        r=relationship_network(paths)
        doc=build_atlas(paths)
        self.assertEqual(self.payload(doc),r)
        self.assertIn(_digest(r),doc)

    def test_navigation(self):
        doc=build_atlas(self.sample())
        parser=Links()
        parser.feed(doc)
        self.assertEqual(len(parser.ids),len(set(parser.ids)))
        self.assertTrue(all(h.startswith("#") and h[1:] in parser.ids for h in parser.hrefs))
        self.assertIn("record-R0001",parser.ids)
        self.assertIn("diagram-1-title",parser.ids)

    def test_static_privacy(self):
        paths=[self.make("private","salainen kivi"),
               self.make("b","salainen kivi\nmeri")]
        doc=build_atlas(paths)
        p=Links()
        p.feed(doc)
        self.assertIn("Content-Security-Policy",doc)
        self.assertNotIn("script",p.tags)
        self.assertNotIn("iframe",p.tags)
        self.assertNotIn("form",p.tags)
        self.assertNotIn("salainen",doc)
        self.assertNotIn(str(self.root),doc)
        self.assertNotIn("private",doc)
        self.assertEqual(doc,build_atlas(paths))

    def test_nontransitive_diagram(self):
        doc=build_atlas(self.sample())
        self.assertIn("3 records; 2 direct links; 1 missing direct links",doc)
        svg=re.search(r'<figure><svg.*?</svg>',doc,re.S).group()
        self.assertEqual(svg.count("<line "),2)
        self.assertEqual(svg.count("<circle "),3)
        self.assertIn("not time direction",doc)

    def test_empty_and_isolated(self):
        doc=build_atlas([self.make("a","[Verse]"),self.make("b","meri")])
        self.assertIn("No linked components",doc)
        self.assertIn("<td>Empty</td>",doc)
        self.assertIn("<td>Isolated nonempty</td>",doc)
        self.assertNotIn("<figure>",doc)

    def test_diagram_node_budget(self):
        r=relationship_network(self.sample())
        with patch("klone.local_lyric_atlas.MAX_DIAGRAM_NODES",2):
            doc=render_atlas(r)
        self.assertNotIn("<figure>",doc)
        self.assertIn("Diagrams rendered: 0; omitted: 1",doc)
        self.assertEqual(self.payload(doc),r)

    def test_diagram_count_and_total_budget(self):
        paths=self.sample()+[self.make("f","sade"),self.make("g","sade\nmaa")]
        r=relationship_network(paths)
        for key,value in (("MAX_DIAGRAMS",1),("MAX_TOTAL_DIAGRAM_NODES",3)):
            with self.subTest(key=key),patch("klone.local_lyric_atlas."+key,value):
                doc=render_atlas(r)
                self.assertEqual(doc.count("<figure>"),1)
                self.assertIn("Diagrams rendered: 1; omitted: 1",doc)
                self.assertEqual(self.payload(doc),r)

    def test_output_budget(self):
        r=relationship_network(self.sample())
        with patch("klone.local_lyric_atlas.MAX_HTML_BYTES",10):
            with self.assertRaisesRegex(ValueError,"HTML byte budget"):
                render_atlas(r)

    def test_single_analysis_and_escape(self):
        paths=self.sample()
        r=relationship_network(paths)
        r["limitations"].append("<script>alert(1)</script>")
        with patch("klone.local_lyric_atlas.relationship_network",return_value=r) as call:
            doc=build_atlas(paths)
            call.assert_called_once_with(paths)
        self.assertNotIn("<script>",doc)
        self.assertEqual(self.payload(doc),r)

    def test_cli(self):
        paths=self.sample()
        args=[sys.executable,"-m","klone.local_lyric_atlas",*map(str,paths)]
        x=subprocess.check_output(args)
        self.assertEqual(x,subprocess.check_output(args))
        self.assertEqual(x.decode(),build_atlas(paths))
        paths[0].unlink()
        r=subprocess.run(args,capture_output=True)
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,b"")
