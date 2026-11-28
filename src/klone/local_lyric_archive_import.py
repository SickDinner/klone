"""Import explicitly selected local lyric manifests without network access."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import stat

from .local_art_lyrics_study import MAX_BYTES, MAX_LINES, MAX_LINE_CHARS, SECTION, _words
from .local_lyric_similarity import MAX_TOKENS

MAX_MANIFEST_BYTES = 32 * 1024 * 1024
MAX_RELEASES = 2500
MAX_UNIQUE_BYTES = 16 * 1024 * 1024
MAX_UNIQUE_TOKENS = 1000000
INPUT_SCHEMA = "klone.lyric_import.v1"
STATUS = ("complete", "partial", "missing")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _metadata(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("invalid release metadata")
    value.encode("utf-8", errors="strict")
    return value


def _read(path):
    p = Path(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("expected regular local manifest file")
    with p.open("rb") as stream:
        data = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("manifest byte budget exceeded")
    return data


def _text_bytes(value):
    if not isinstance(value, str):
        raise ValueError("present lyrics must be a string")
    data = value.encode("utf-8", errors="strict")
    if len(data) > MAX_BYTES:
        raise ValueError("lyric byte budget exceeded")
    lines = data.decode("utf-8-sig").splitlines()
    if len(lines) > MAX_LINES or any(len(line) > MAX_LINE_CHARS for line in lines):
        raise ValueError("lyric line budget exceeded")
    words = sum(len(_words(line)) for line in lines if not SECTION.fullmatch(line.strip()))
    if not 1 <= words <= MAX_TOKENS:
        raise ValueError("present lyrics require nonempty bounded lexical content")
    return data, words


def _prepare(path):
    return _prepare_bytes(_read(path))


def _prepare_bytes(raw):
    if len(raw)>MAX_MANIFEST_BYTES:
        raise ValueError("manifest byte budget exceeded")
    root = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    if not isinstance(root, dict) or set(root) != {"schema", "releases"} or root["schema"] != INPUT_SCHEMA:
        raise ValueError("invalid manifest schema")
    rows = root["releases"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_RELEASES:
        raise ValueError("invalid release count")
    objects = {}
    records = []
    identities = set()
    counts = Counter()
    unique_bytes = unique_tokens = 0
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != {"source", "release_id", "title", "status", "lyrics"}:
            raise ValueError("invalid release fields")
        source = _metadata(row["source"], 128)
        release_id = _metadata(row["release_id"], 256)
        title = _metadata(row["title"], 1024)
        key = (source, release_id)
        if key in identities:
            raise ValueError("duplicate source and release_id")
        identities.add(key)
        status = row["status"]
        if status not in STATUS:
            raise ValueError("invalid lyric status")
        counts[status] += 1
        record_id = None
        if status == "missing":
            if row["lyrics"] is not None:
                raise ValueError("missing lyrics must be null")
        else:
            data, words = _text_bytes(row["lyrics"])
            digest = _digest(data)
            record_id = "lyrics:" + digest
            if digest not in objects:
                unique_bytes += len(data)
                unique_tokens += words
                if unique_bytes > MAX_UNIQUE_BYTES or unique_tokens > MAX_UNIQUE_TOKENS:
                    raise ValueError("unique lyric collection budget exceeded")
                objects[digest] = (data, words)
            elif objects[digest] != (data, words):
                raise ValueError("inconsistent exact-byte digest")
        records.append({"selection_index": index, "source": source, "release_id": release_id,
                        "title": title, "status": status, "record_id": record_id})
    inventory = {"release_count": len(records),
                 "status_counts": {k: counts[k] for k in STATUS},
                 "present_release_count": len(records) - counts["missing"],
                 "unique_text_count": len(objects),
                 "duplicate_text_references": len(records) - counts["missing"] - len(objects),
                 "unique_text_bytes": unique_bytes, "unique_word_tokens": unique_tokens}
    report = {"schema": "klone.local_lyric_archive_import.v1",
              "manifest_sha256": _digest(raw), "inventory": inventory,
              "releases": records,
              "texts": [{"record_id": "lyrics:" + d, "sha256": d,
                         "relative_path": d + ".txt", "byte_count": len(data),
                         "word_count": words} for d, (data, words) in sorted(objects.items())],
              "limitations": [
                  "Status and metadata are supplied by the owner, not independently verified.",
                  "Only exact UTF-8 bytes share a text object; release records and different versions remain distinct.",
                  "Missing lyrics have no text object. Partial lyrics remain partial.",
                  "No network, automatic acquisition, inferred chronology or semantic merging.",
                  "Metadata in this report is private local content; do not publish it unintentionally.",
                  "Export uses a new directory and never replaces an existing directory. Interrupted exports may remain incomplete.",
              ]}
    return report, objects


def inspect_manifest(path):
    return _prepare(path)[0]


def _json(report):
    return json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _write_new(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)


def export_manifest(path, output_dir):
    report, objects = _prepare(path)
    root = Path(output_dir)
    # Explicit new directory only. Manifest is written last as a completion marker.
    root.mkdir(mode=0o700)
    created = []
    try:
        for d, (data, _) in sorted(objects.items()):
            target = root / (d + ".txt")
            created.append(target)
            _write_new(target, data)
        target = root / "catalog.json"
        created.append(target)
        _write_new(target, _json(report).encode("utf-8"))
    except (OSError, ValueError):
        for target in reversed(created):
            target.unlink(missing_ok=True)
        root.rmdir()
        raise
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest")
    p.add_argument("--output-dir", help="new local directory; omit for read-only inspection")
    a = p.parse_args(argv)
    try:
        report = (inspect_manifest(a.manifest) if a.output_dir is None
                  else export_manifest(a.manifest, a.output_dir))
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Lyric import failed: " + str(exc) + "\n")
    print(_json(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
