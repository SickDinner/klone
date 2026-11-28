import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from html import unescape
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from klone.local_creative_studio import build_studio, render_studio, main
from klone.creative_studio_overview import render_overview, SECTIONS


def payloads(doc):
    return [json.loads(unescape(x)) for x in re.findall(r"<pre>(.*?)</pre>",doc,re.S)]


class CreativeStudioOverviewV141(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.root = root
        self.a = root/"a.png"
        self.b = root/"b.png"
        Image.new("RGB",(8,8),(0,0,0)).save(self.a)
        Image.new("RGB",(8,8),(255,255,255)).save(self.b)
        self.items = [("image",self.a),("image",self.b)]
        self.studio = build_studio(self.items)

    def test_payload_preservation(self):
        before = render_studio(self.studio)
        after = render_overview(self.studio)
        self.assertEqual(payloads(before),payloads(after))
        self.assertEqual(render_studio(self.studio),before)

    def test_navigation(self):
        doc = render_overview(self.studio)
        ids = re.findall(r' id="([^"]+)"',doc)
        self.assertEqual(len(ids),len(set(ids)))
        for target in re.findall(r'href="#([^"]+)"',doc):
            self.assertIn(target,ids)
        for ident,_ in SECTIONS:
            self.assertIn('href="#'+ident+'"',doc)
        self.assertIn('href="#studio-overview"',doc)

    def test_missing_not_selected(self):
        doc = render_overview(self.studio)
        self.assertIn("Not selected</strong>Lyric corpus records",doc)
        self.assertIn("Not selected</strong>Observation trials",doc)
        self.assertIn("insufficient_records",doc)

    def test_observation_origin_and_counts(self):
        r = build_studio(self.items,trials=[(1,2,"first"),(1,2,"unsure")],
                         tolerance=1,observation_kind="synthetic")
        doc = render_overview(r)
        self.assertIn("Declared observation origin: synthetic.",doc)
        self.assertIn("Supplied judgments, not accuracy estimates",doc)
        self.assertIn("<td>0</td><td>1</td><td>1</td><td>0</td><td>1</td>",doc)
        self.assertEqual(payloads(doc),payloads(render_studio(r)))

    def test_replay_privacy_and_static_output(self):
        a = render_overview(self.studio)
        self.assertEqual(a,render_overview(self.studio))
        self.assertIn("KLONE V14.1 | Creative Studio overview",a)
        self.assertNotIn("<script",a.lower())
        self.assertNotIn(str(self.root),a)
        self.assertIn("Content-Security-Policy",a)

    def test_cli_opt_in_and_failure(self):
        args = ["--item","image",str(self.a)]
        with patch("klone.local_creative_studio.build_study",return_value=self.studio["lab"]):
            # Use actual matching selections for the prebuilt laboratory.
            args += ["--item","image",str(self.b)]
            for flags,renderer in (([],render_studio),(["--overview"],render_overview)):
                with self.subTest(flags=flags):
                    out = io.StringIO()
                    with redirect_stdout(out):
                        self.assertEqual(main(args+flags),0)
                    self.assertEqual(out.getvalue(),renderer(self.studio)+"\n")
            self.studio["lab"]["reference_validation"]["status_counts"] = {"failed":1}
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(args+["--overview"]),1)
            self.assertIn("<td>Reference numerical checks</td><td>0</td><td>1</td>",out.getvalue())
