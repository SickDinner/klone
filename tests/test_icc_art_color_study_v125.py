"""Tests of ICC-aware artwork color interpretation."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageCms
from klone.icc_art_color_study import analyze_icc_colors, main


def synthetic_linear_profile():
    """Synthetic matrix RGB profile: sRGB primaries, identity tone curves."""
    data = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    n = struct.unpack_from(">I",data,128)[0]
    changed = set()
    for i in range(n):
        offset = 132+12*i
        tag,start,size = struct.unpack_from(">4sII",data,offset)
        if tag in (b"rTRC",b"gTRC",b"bTRC"):
            if size < 12:
                raise ValueError("unexpected generated profile curve")
            data[start:start+12] = b"curv"+b"\0"*8
            struct.pack_into(">I",data,offset+8,12)
            changed.add(tag)
    if len(changed)!=3:
        raise ValueError("generated profile lacks RGB curves")
    return bytes(data)


class ICCArtColorStudyV125(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"private_art.png"

    def image(self,color,mode="RGB",size=(8,8),**kwargs):
        Image.new(mode,size,color).save(self.path,**kwargs)
        return analyze_icc_colors(self.path)

    def test_no_profile_is_assumption(self):
        r = self.image((128,128,128))
        self.assertEqual(r["color_management"]["status"],"no_icc_assumed_srgb")
        self.assertAlmostEqual(r["assumed_srgb_metrics"]["mean_lab_d65"][0],53.585,places=3)
        self.assertIsNone(r["icc_converted_srgb_metrics"])
        self.assertIsNone(r["profile_interpretation_difference"])

    def test_srgb_profile_identity(self):
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        r = self.image((128,64,192),icc_profile=icc)
        self.assertEqual(r["color_management"]["status"],"embedded_rgb_icc_converted")
        self.assertEqual(r["color_management"]["embedded_profile_sha256"],hashlib.sha256(icc).hexdigest())
        self.assertLess(r["profile_interpretation_difference"]["max_delta_e76_d65"],1)

    def test_linear_profile_conversion(self):
        r = self.image((128,128,128),icc_profile=synthetic_linear_profile())
        self.assertAlmostEqual(r["icc_converted_srgb_metrics"]["mean_lab_d65"][0],76.25,delta=.4)
        self.assertGreater(r["profile_interpretation_difference"]["mean_delta_e76_d65"],20)

    def test_linear_alpha_compositing(self):
        r = self.image((0,0,0,128),mode="RGBA")
        self.assertAlmostEqual(r["assumed_srgb_metrics"]["mean_lab_d65"][0],75.95,delta=.2)
        self.assertEqual(r["sampling"]["nonopaque_samples"],64)
        r = self.image((255,0,0,0),mode="RGBA",icc_profile=synthetic_linear_profile())
        self.assertAlmostEqual(r["icc_converted_srgb_metrics"]["mean_lab_d65"][0],100,places=4)
        self.assertEqual(r["profile_interpretation_difference"]["max_delta_e76_d65"],0)

    def test_rgb_primary_chroma(self):
        r = self.image((255,0,0))
        l,a,b = r["assumed_srgb_metrics"]["mean_lab_d65"]
        self.assertAlmostEqual(l,53.2408,places=3)
        self.assertAlmostEqual(a,80.0925,places=3)
        self.assertAlmostEqual(b,67.2032,places=3)
        self.assertGreater(r["assumed_srgb_metrics"]["mean_chroma_cab"],100)

    def test_grid_and_variance(self):
        r = self.image((0,0,0),size=(512,256))
        self.assertEqual(r["sampling"]["size"],[256,128])
        self.assertEqual(r["sampling"]["sample_count"],32768)
        im = Image.new("RGB",(2,1))
        im.putdata([(0,0,0),(255,255,255)])
        im.save(self.path)
        m = analyze_icc_colors(self.path)["assumed_srgb_metrics"]
        self.assertAlmostEqual(m["mean_lab_d65"][0],50,places=4)
        self.assertAlmostEqual(m["lightness_population_sd"],50,places=4)

    def test_exif_orientation(self):
        exif = Image.Exif()
        exif[274] = 6
        self.path = self.path.with_suffix(".jpg")
        r = self.image((128,128,128),size=(4,8),exif=exif)
        self.assertEqual(r["source"]["oriented_size"],[8,4])

    def test_other_png_tags(self):
        from PIL.PngImagePlugin import PngInfo
        meta = PngInfo()
        meta.add(b"gAMA",struct.pack(">I",100000))
        r = self.image((128,128,128),pnginfo=meta)
        self.assertEqual(r["color_management"]["other_png_color_tags_not_applied"],["gamma"])
        self.assertIsNone(r["icc_converted_srgb_metrics"])

    def test_invalid_and_non_rgb_profiles(self):
        for icc in (b"not a profile",ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()):
            with self.subTest(length=len(icc)),self.assertRaises(ValueError):
                self.image((128,128,128),icc_profile=icc)
        with patch("klone.icc_art_color_study.MAX_ICC_BYTES",2),self.assertRaises(ValueError):
            self.image((128,128,128),icc_profile=synthetic_linear_profile())

    def test_limits_and_unsupported_mode(self):
        with patch("klone.icc_art_color_study.MAX_PIXELS",4),self.assertRaises(ValueError):
            self.image((0,0,0))
        with self.assertRaises(ValueError):
            self.image(128,mode="L")
        with patch("klone.icc_art_color_study.features.check",return_value=False),self.assertRaises(ValueError):
            self.image((0,0,0),icc_profile=synthetic_linear_profile())

    def test_replay_and_privacy(self):
        r = self.image((128,128,128),icc_profile=synthetic_linear_profile())
        self.assertEqual(r,analyze_icc_colors(self.path))
        self.assertEqual(r["source"]["sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertNotIn("private_art",json.dumps(r))
        self.assertTrue(r["color_management"]["littlecms_version"])

    def test_cli(self):
        r = self.image((0,0,0))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            main([str(self.path.parent/"missing.png")])
        self.assertEqual(exc.exception.code,2)
