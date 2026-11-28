"""ICC-aware, bounded local artwork color descriptors.

The unprofiled interpretation and ICC-converted interpretation are kept
separate. No claim of calibrated display appearance or observer preference.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path

from PIL import Image, ImageOps, features, __version__ as pillow_version
from .local_art_image_study import _read_image, MAX_PIXELS, ANALYSIS_SIDE
from .perceptual_color_study import MATRIX, WHITE, _linear

MAX_ICC_BYTES = 1024 * 1024


def _lab_from_linear(rgb):
    xyz = [math.fsum(a*b for a,b in zip(row,rgb)) for row in MATRIX]
    delta = 6/29
    def f(t):
        return t**(1/3) if t > delta**3 else t/(3*delta**2)+4/29
    x,y,z = (f(v/w) for v,w in zip(xyz,WHITE))
    return (116*y-16,500*(x-y),200*(y-z))


def _sample_descriptors(rgb, alpha):
    labs = []
    for pixel,a in zip(rgb.get_flattened_data(), alpha, strict=True):
        weight = a/255
        linear = tuple(weight*_linear(c)+(1-weight) for c in pixel)
        labs.append(_lab_from_linear(linear))
    n = len(labs)
    return ({
        "mean_lab_d65": [math.fsum(p[i] for p in labs)/n for i in range(3)],
        "mean_chroma_cab": math.fsum(math.hypot(p[1],p[2]) for p in labs)/n,
        "lightness_population_sd": _lightness_sd(labs),
    },labs)


def _lightness_sd(labs):
    mean = math.fsum(p[0] for p in labs)/len(labs)
    return math.sqrt(math.fsum((p[0]-mean)**2 for p in labs)/len(labs))


def analyze_icc_colors(path):
    data = _read_image(path)
    with Image.open(io.BytesIO(data),formats=["PNG","JPEG"]) as source:
        if source.width*source.height > MAX_PIXELS:
            raise ValueError("image pixel limit exceeded")
        if getattr(source,"n_frames",1)!=1:
            raise ValueError("animated images are not supported")
        if source.mode not in ("RGB","RGBA"):
            raise ValueError("expected decoded RGB or RGBA artwork")
        fmt,mode = source.format,source.mode
        present = "icc_profile" in source.info
        icc = source.info.get("icc_profile")
        other_tags = [k for k in ("gamma","chromaticity","srgb") if k in source.info]
        if present and (not isinstance(icc,bytes) or not icc or len(icc)>MAX_ICC_BYTES):
            raise ValueError("invalid or oversized embedded ICC profile")
        oriented = ImageOps.exif_transpose(source)
        w,h = oriented.size
        scale = max(w,h)
        size = (max(1,w*ANALYSIS_SIDE//scale),max(1,h*ANALYSIS_SIDE//scale)) if scale>ANALYSIS_SIDE else (w,h)
        rgba = oriented.convert("RGBA").resize(size,Image.Resampling.NEAREST)
        alpha = list(rgba.getchannel("A").get_flattened_data())
        baseline = rgba.convert("RGB")

    baseline_metrics, baseline_labs = _sample_descriptors(baseline,alpha)
    converted_metrics = None
    difference = None
    cms_version = None
    if present:
        if not features.check("littlecms2"):
            raise ValueError("LittleCMS is required for embedded ICC conversion")
        from PIL import ImageCms
        try:
            profile = ImageCms.getOpenProfile(io.BytesIO(icc))
            if profile.profile.xcolor_space.strip() != "RGB":
                raise ValueError("embedded ICC profile is not RGB")
            converted = ImageCms.profileToProfile(
                baseline,profile,ImageCms.createProfile("sRGB"),
                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                outputMode="RGB")
        except ImageCms.PyCMSError as exc:
            raise ValueError("embedded ICC conversion failed") from exc
        cms_version = features.version("littlecms2")
        converted_metrics, converted_labs = _sample_descriptors(converted,alpha)
        deltas = [math.dist(a,b) for a,b in zip(baseline_labs,converted_labs,strict=True)]
        difference = {"mean_delta_e76_d65":math.fsum(deltas)/len(deltas),
                      "max_delta_e76_d65":max(deltas)}

    return {
        "schema":"klone.icc_art_color_study.v1",
        "source":{"sha256":hashlib.sha256(data).hexdigest(),"format":fmt,
                  "decoded_mode":mode,"oriented_size":[w,h]},
        "color_management":{
            "status":"embedded_rgb_icc_converted" if present else "no_icc_assumed_srgb",
            "embedded_profile_sha256":hashlib.sha256(icc).hexdigest() if present else None,
            "embedded_profile_bytes":len(icc) if present else None,
            "other_png_color_tags_not_applied":other_tags,
            "rendering_intent":"relative_colorimetric" if present else None,
            "pillow_version":pillow_version,"littlecms_version":cms_version,
        },
        "sampling":{"size":list(size),"sample_count":len(alpha),"method":"nearest_grid",
                    "nonopaque_samples":sum(a<255 for a in alpha),
                    "matte":"linear_srgb_white"},
        "assumed_srgb_metrics":baseline_metrics,
        "icc_converted_srgb_metrics":converted_metrics,
        "profile_interpretation_difference":difference,
        "limitations":[
            "Explicit still PNG/JPEG artworks, decoded RGB/RGBA only; same byte and pixel limits as V11.2.",
            "EXIF orientation applied; at most 256 samples per side using nearest-neighbor sampling.",
            "Embedded RGB ICC profiles at most 1 MiB; invalid or unsupported profiles are rejected, not silently ignored.",
            "Other PNG color tags are not applied; absent ICC uses an explicitly assumed sRGB interpretation.",
            "ICC conversion targets 8-bit sRGB with relative colorimetric intent; out-of-gamut information may be lost.",
            "Alpha composited over white in linear sRGB after color interpretation.",
            "CIELAB D65 and Delta E 76 describe sampled numerical colors, not measured display appearance.",
            "No profile difference reported without an embedded ICC transform; null is not zero.",
            "Results depend on decoder, sampling and LittleCMS; no empirical observer or aesthetic quality validation.",
            "No original pixels, metadata descriptions, file paths, network or persistent writes in the report.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image",type=Path)
    args = parser.parse_args(argv)
    try:
        report = analyze_icc_colors(args.image)
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        parser.exit(2,"ICC artwork study failed: "+str(exc)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
