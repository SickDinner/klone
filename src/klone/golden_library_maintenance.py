"""Owner-run local maintenance for KLONE Kultakantiset.

Read-only integrity diagnostics and *explicit* owner-controlled export.
No network uploads, no automatic backups, no third-party service, no
copyrighted fulltext. Exports are owner metadata, and still personal.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import stat

from .golden_library import (
    DEFAULT_ROOT, GoldenLibrary, GoldenError, MAX_ENTRIES,
)

KIND = "klone-golden-library-owner-snapshot-v1"
MAX_SNAPSHOT_BYTES = 48 * 1024 * 1024

def _canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")

def health(library: GoldenLibrary):
    """SQLite physical check, NOT verification of article or scientific claims."""
    quick = library.db.execute("PRAGMA quick_check").fetchone()[0]
    works = library.db.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    receipts = library.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
    disabled = library.db.execute(
        "SELECT COUNT(*) FROM excluded_seed_books"
    ).fetchone()[0]
    return {
        "kind": "klone-golden-library-maintenance-v1",
        "sqlite_quick_check_ok": quick == "ok",
        "sqlite_quick_check_result": quick if quick == "ok" else "failed",
        "selected_works": works,
        "selection_and_revision_audit_events": receipts,
        "owner_excluded_seed_books": disabled,
        "copyrighted_fulltexts_checked": False,
        "factual_truth_verified": False,
        "read_only": library.read_only,
        "core_memory_read": False, "core_memory_write": False,
        "model_api_calls": 0,
    }

def snapshot_payload(library: GoldenLibrary, *, include_personal_notes=False):
    if type(include_personal_notes) is not bool:
        raise GoldenError("explicit boolean personal notes flag required")
    entries=[]
    offset=0
    while offset < MAX_ENTRIES:
        batch=library.catalog(limit=300, offset=offset)
        if not batch:
            break
        for record in batch:
            item=dict(record)
            if not include_personal_notes:
                item["owner_context"] = "[redacted: private owner meaning note]"
            entries.append(item)
        offset += len(batch)
    payload = {
        "kind": KIND,
        "entries": entries,
        "entry_count": len(entries),
        "private_owner_notes_included": include_personal_notes,
        "includes_original_copyrighted_fulltexts": False,
        "owner_selected_not_scientifically_verified": True,
    }
    receipt=sha256(_canonical(payload)).hexdigest()
    return payload, receipt

def export_snapshot(library: GoldenLibrary, destination, *,
                    owner_confirmed=False, include_personal_notes=False):
    """Safe exclusive local snapshot; never overwrites a previous backup."""
    if not owner_confirmed:
        raise GoldenError("owner must authorize creating an exported snapshot")
    payload, receipt = snapshot_payload(
        library, include_personal_notes=include_personal_notes)
    envelope = {
        "manifest": payload,
        "snapshot_sha256": receipt,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    data=(json.dumps(envelope, ensure_ascii=False, sort_keys=True,
                     indent=2)+"\n").encode("utf-8")
    if len(data) > MAX_SNAPSHOT_BYTES:
        raise GoldenError("snapshot size exceeds local safety limit")
    path=Path(destination).expanduser().absolute()
    if not path.parent.is_dir():
        raise GoldenError("snapshot directory must already exist")
    flags=os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os,"O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd=os.open(str(path), flags, 0o600)
    except FileExistsError:
        raise GoldenError("snapshot destination exists; overwrite forbidden") from None
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    return {
        "kind": "klone-golden-library-snapshot-export-receipt-v1",
        "destination": str(path),
        "selected_entry_count": payload["entry_count"],
        "private_owner_notes_included": include_personal_notes,
        "file_permissions_private_requested": True,
        "snapshot_sha256": receipt,
        "bytes_written": len(data),
        "no_network_calls": True,
        "core_memory_write": False,
    }

def verify_snapshot(filepath):
    path=Path(filepath).expanduser().absolute()
    if not path.is_file() or path.stat().st_size > MAX_SNAPSHOT_BYTES:
        raise GoldenError("snapshot absent or exceeds size limit")
    try:
        envelope=json.loads(path.read_text(encoding="utf-8"))
        payload=envelope["manifest"]
        checksum=envelope["snapshot_sha256"]
        if payload["kind"] != KIND or type(payload["entries"]) is not list:
            raise GoldenError("unsupported snapshot format")
        if type(payload["entry_count"]) is not int or (
            payload["entry_count"] != len(payload["entries"])
        ):
            raise GoldenError("snapshot count mismatch")
        if payload["entry_count"] > MAX_ENTRIES:
            raise GoldenError("snapshot exceeds entry count limit")
        if type(checksum) is not str or len(checksum) != 64:
            raise GoldenError("invalid snapshot checksum")
        verified=sha256(_canonical(payload)).hexdigest() == checksum
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise GoldenError("invalid snapshot metadata or JSON") from exc
    return {
        "kind": "klone-golden-library-snapshot-check-v1",
        "hash_matches": verified,
        "selected_entry_count": payload["entry_count"],
        "private_owner_notes_included": payload["private_owner_notes_included"],
        "local_integrity_only_not_authenticity_or_truth": True,
        "no_import_performed": True,
        "model_api_calls": 0, "core_memory_write": False,
    }

def main(argv=None):
    p=argparse.ArgumentParser(
        description="KLONE Kultakantiset – paikallinen ylläpito ja vienti")
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("health")
    exp=sub.add_parser("export")
    exp.add_argument("--output",required=True)
    exp.add_argument("--owner-confirmed",action="store_true")
    exp.add_argument("--include-personal-notes",action="store_true")
    check=sub.add_parser("verify")
    check.add_argument("--file",required=True)
    args=p.parse_args(argv)
    try:
        if args.action=="verify":
            result=verify_snapshot(args.file)
        else:
            with GoldenLibrary(args.root,read_only=True) as db:
                if args.action=="health":
                    result=health(db)
                else:
                    result=export_snapshot(
                        db,args.output,
                        owner_confirmed=args.owner_confirmed,
                        include_personal_notes=args.include_personal_notes)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except GoldenError as exc:
        p.error(str(exc))

if __name__=="__main__":
    main()
