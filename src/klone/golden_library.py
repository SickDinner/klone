"""KLONE Kultakantiset (Golden Library) — owner-selected cultural canon.

A self-contained SQLite metadata library. Gold = an OWNER'S cultural choice,
not scientific truth, permission, ranking or consent to private profiling.
No automatic import of books/films, private journals, copyrighted fulltexts,
user history, substance procedures, GPT calls or core-memory writes.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

DB_NAME = "golden_library.sqlite3"
CANON_VERSION = "klone-golden-library-v1"
DEFAULT_ROOT = Path.home() / "klone-var/golden-library"
MAX_MB = 128
MAX_ENTRIES = 20_000
TYPES = ("kirja", "elokuva", "sarja", "musiikki", "peli", "harrastus",
         "hahmo", "historia", "taide", "tieteenala", "henkilö",
         "paikka", "kulttuuri", "yhteisö", "ilmiö", "idea", "muu")
SOURCES = ("owner_selected_in_conversation_20261202", "owner_explicit_cli")
IDENTITY = re.compile(r"[a-z0-9][a-z0-9-]{1,110}\Z")
MOTIF = re.compile(r"[a-z0-9äöå-]{3,48}\Z", re.I)

# ONLY two works explicitly requested as foundational books by the owner.
# Copyrighted Part I is not reproduced. Part II online permission is
# not a blanket right to mirror/translate/redistribute all of Erowid.
SEED_GOLD = (
    {
        "entry_id": "pihkal",
        "title": "PiHKAL: A Chemical Love Story",
        "author": "Alexander Shulgin; Ann Shulgin",
        "publication_year": 1991,
        "type": "kirja",
        "motifs": ("psykofarmakologian-historia", "kokemustutkimus",
                   "tutkimusetiikka", "kulttuurihistoria",
                   "tietoisuus", "monitieteisyys"),
        "owner_context": (
            "Omistajan Kultakantiseksi nimeämä Narco Goatian "
            "psykonautiikan ja tietoisuudentutkimuksen perusteos."
        ),
        "original_url": "https://www.erowid.org/library/books_online/pihkal/pihkal.shtml",
        "rights_note": (
            "Ensimmäisen osan tekijänoikeus pidätetty. Toisen osan "
            "julkaisulupa on selvitettävä käyttötapakohtaisesti; "
            "Erowidin saatavuus ei yksin oikeuta kopiointiin."
        ),
        "digital_access": "part_ii_link_only_part_i_rights_reserved",
        "source_note": "omistajan_nimeämä_teos",
    },
    {
        "entry_id": "tihkal",
        "title": "TiHKAL: The Continuation",
        "author": "Alexander Shulgin; Ann Shulgin",
        "publication_year": 1997,
        "type": "kirja",
        "motifs": ("psykofarmakologian-historia", "kokemustutkimus",
                   "tutkimusetiikka", "kulttuurihistoria",
                   "tietoisuus", "monitieteisyys"),
        "owner_context": (
            "Omistajan Kultakantiseksi nimeämä teos; historia, "
            "tietoisuudentutkimus ja tutkimuskirjallisuuden yhteydet."
        ),
        "original_url": "https://www.erowid.org/library/books_online/tihkal/tihkal.shtml",
        "rights_note": (
            "Ensimmäinen osa suojattu. Toinen osa saatavilla "
            "Erowidissa erityisin ei-kaupallisin ja attribuutioehdoin; "
            "suomennoksille ja uudelleenjakelulle lupa tarkistettava."
        ),
        "digital_access": "part_ii_special_conditions_part_i_rights_reserved",
        "source_note": "omistajan_nimeämä_teos",
    },
)

class GoldenError(ValueError):
    pass


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_item(item):
    if type(item) is not dict:
        raise GoldenError("invalid golden library item")
    if type(item.get("entry_id")) is not str or not IDENTITY.fullmatch(item["entry_id"]):
        raise GoldenError("invalid id; use lower-case letters, digits and hyphens")
    if item.get("type") not in TYPES:
        raise GoldenError("unapproved media kind")
    for field, cap in (("title", 240), ("author", 240),
                       ("owner_context", 750), ("rights_note", 750),
                       ("source_note", 120), ("digital_access", 120),
                       ("original_url", 700)):
        value = item.get(field)
        if type(value) is not str or not 1 <= len(value.strip()) <= cap:
            raise GoldenError("missing or oversized " + field)
    if type(item.get("publication_year")) is not int or not (
            0 <= item["publication_year"] <= 2100):
        raise GoldenError("invalid publication year")
    motifs = item.get("motifs")
    if type(motifs) not in (tuple,list) or not 1 <= len(motifs) <= 16:
        raise GoldenError("1..16 curated motifs required")
    if len(set(motifs)) != len(motifs) or not all(
        type(t) is str and MOTIF.fullmatch(t) for t in motifs
    ):
        raise GoldenError("unsafe or duplicate motifs")
    if item["original_url"] != "owner://no-source-link":
        try:
            u = urlsplit(item["original_url"])
            hostname, port = u.hostname, u.port
        except ValueError:
            raise GoldenError("malformed external source URL") from None
        if (u.scheme != "https" or not hostname or
            u.username is not None or u.password is not None or
            port not in (None, 443) or
            len(item["original_url"]) > 700):
            raise GoldenError("source URL must be safe HTTPS or owner placeholder")


class GoldenLibrary:
    def __init__(self, root=None, *, read_only=False):
        self.root = Path(root or DEFAULT_ROOT).expanduser().resolve()
        self.path = self.root / DB_NAME
        self.read_only = bool(read_only)
        if read_only:
            if not self.path.is_file():
                raise GoldenError("Kultakantiset has not been initialized")
            from urllib.parse import quote
            self.db = sqlite3.connect(
                "file:" + quote(str(self.path), safe="/") + "?mode=ro",
                uri=True, timeout=15
            )
            self.db.row_factory = sqlite3.Row
            return
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=15000")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS works(
            entry_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            publication_year INTEGER NOT NULL,
            kind TEXT NOT NULL,
            motifs_json TEXT NOT NULL,
            owner_context TEXT NOT NULL,
            original_url TEXT NOT NULL,
            rights_note TEXT NOT NULL,
            digital_access TEXT NOT NULL,
            source_note TEXT NOT NULL,
            selected_by_owner INTEGER NOT NULL CHECK(selected_by_owner=1),
            scientific_truth_verified INTEGER NOT NULL CHECK(scientific_truth_verified=0),
            fulltext_archived INTEGER NOT NULL CHECK(fulltext_archived=0),
            added_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit(
            audit_id INTEGER PRIMARY KEY,
            event_name TEXT NOT NULL,
            entry_id TEXT NOT NULL,
            user_selection_origin TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS excluded_seed_books (
            entry_id TEXT PRIMARY KEY,
            disabled_by_owner_at TEXT NOT NULL
        );
        """)
        for item in SEED_GOLD:
            self.add(item, selection_source=SOURCES[0], allow_seed=True)

    def __enter__(self):
        return self

    def __exit__(self, typ, val, tb):
        self.db.close()

    def add(self, item, *, selection_source, allow_seed=False):
        if self.read_only:
            raise GoldenError("read-only library")
        if selection_source not in SOURCES:
            raise GoldenError("selection must be explicit and attributed")
        if selection_source == SOURCES[0] and not allow_seed:
            raise GoldenError("conversation owner selections cannot be forged")
        validate_item(item)
        if self.db.execute(
            "SELECT 1 FROM works WHERE entry_id=?", (item["entry_id"],)
        ).fetchone():
            return False  # duplicate selection never overrides owner notes
        if allow_seed and self.db.execute(
            "SELECT 1 FROM excluded_seed_books WHERE entry_id=?",
            (item["entry_id"],)
        ).fetchone():
            return False  # an explicit unselection always beats seed defaults
        if self.db.execute("SELECT COUNT(*) FROM works").fetchone()[0] >= MAX_ENTRIES:
            raise GoldenError("library entry limit reached")
        try:
            with self.db:
                if not allow_seed:
                    self.db.execute(
                        "DELETE FROM excluded_seed_books WHERE entry_id=?",
                        (item["entry_id"],)
                    )
                self.db.execute("""
                    INSERT INTO works VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (item["entry_id"], item["title"], item["author"],
                      item["publication_year"], item["type"],
                      json.dumps(item["motifs"], ensure_ascii=False),
                      item["owner_context"], item["original_url"],
                      item["rights_note"], item["digital_access"],
                      item["source_note"], 1, 0, 0, _utc()))
                self.db.execute("""
                    INSERT INTO audit(event_name,entry_id,user_selection_origin,created_at)
                    VALUES('owner_selected',?,?,?)
                """, (item["entry_id"], selection_source, _utc()))
        except sqlite3.IntegrityError:
            return False  # safe/idempotent; no overwrite of user's editorial notes
        return True

    def remove(self, entry_id, *, owner_confirmed=False):
        """Unselect a Gold Book: existing note gone; seed cannot restore it."""
        if self.read_only:
            raise GoldenError("read-only library")
        if not owner_confirmed:
            raise GoldenError("owner must explicitly confirm Gold unselection")
        if type(entry_id) is not str or not IDENTITY.fullmatch(entry_id):
            raise GoldenError("invalid unselection ID")
        with self.db:
            row = self.db.execute(
                "SELECT 1 FROM works WHERE entry_id=?", (entry_id,)
            ).fetchone()
            if not row:
                return False
            self.db.execute("DELETE FROM works WHERE entry_id=?", (entry_id,))
            if entry_id in {x["entry_id"] for x in SEED_GOLD}:
                self.db.execute("""
                    INSERT OR REPLACE INTO excluded_seed_books
                    VALUES(?,?)
                """, (entry_id, _utc()))
            self.db.execute("""
                INSERT INTO audit(event_name,entry_id,user_selection_origin,created_at)
                VALUES('owner_unselected',?,?,?)
            """, (entry_id, SOURCES[1], _utc()))
        return True

    def catalog(self, *, kind=None, limit=100, offset=0):
        if kind is not None and kind not in TYPES:
            raise GoldenError("unsupported media kind")
        if type(limit) is not int or not 1 <= limit <= 300:
            raise GoldenError("invalid result limit")
        if type(offset) is not int or not 0 <= offset <= MAX_ENTRIES:
            raise GoldenError("invalid pagination offset")
        sql = "SELECT * FROM works "
        params = []
        if kind:
            sql += "WHERE kind=? "
            params.append(kind)
        sql += "ORDER BY publication_year, entry_id LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        return [self._row(row) for row in self.db.execute(sql, params)]

    def get(self, entry_id):
        if type(entry_id) is not str or not IDENTITY.fullmatch(entry_id):
            raise GoldenError("invalid work id")
        row = self.db.execute(
            "SELECT * FROM works WHERE entry_id=?", (entry_id,)
        ).fetchone()
        return self._row(row) if row else None

    @staticmethod
    def _row(row):
        d = dict(row)
        d["motifs"] = json.loads(d.pop("motifs_json"))
        return d

    def search(self, query, *, limit=40, offset=0):
        """Bounded read-only metadata search; never article fulltext."""
        if type(query) is not str or not 2 <= len(query.strip()) <= 160:
            raise GoldenError("search query must be 2..160 characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise GoldenError("invalid search limit")
        if type(offset) is not int or not 0 <= offset <= MAX_ENTRIES:
            raise GoldenError("invalid search offset")
        words = re.findall(r"(?u)[^\W_]{2,}", query.casefold())[:8]
        if not words:
            raise GoldenError("search must contain actual words")
        filter_one = ("(lower(title) LIKE ? OR lower(author) LIKE ? "
                      "OR lower(motifs_json) LIKE ?)")
        sql = "SELECT * FROM works WHERE " + " AND ".join(
            filter_one for _ in words
        ) + " ORDER BY publication_year, entry_id LIMIT ? OFFSET ?"
        params = []
        for word in words:
            params += ["%" + word + "%"] * 3
        params.extend([limit, offset])
        return {
            "kind": "klone-golden-library-search-v1",
            "query": query,
            "entries": [self._row(row) for row in self.db.execute(sql, params)],
            "limit": limit, "offset": offset,
            "scope": "owner_selected_bibliographic_metadata_only",
            "user_profile_inferred": False,
            "core_memory_read": False, "core_memory_write": False,
            "model_api_calls": 0,
        }

    def revise(self, entry_id, *, motifs=None, why=None,
               owner_confirmed=False):
        """Owner corrects a known Gold record; never edits copyrighted text."""
        if self.read_only:
            raise GoldenError("read-only library")
        if not owner_confirmed:
            raise GoldenError("owner must explicitly confirm Gold revision")
        old = self.get(entry_id)
        if old is None:
            raise GoldenError("cannot revise unknown owner-selected work")
        if motifs is None and why is None:
            raise GoldenError("revision requires motif or owner-context change")
        if motifs is None:
            motifs = old["motifs"]
        if type(motifs) not in (tuple, list) or not 1 <= len(motifs) <= 16:
            raise GoldenError("1..16 curated motifs required")
        if len(set(motifs)) != len(motifs) or not all(
            type(x) is str and MOTIF.fullmatch(x) for x in motifs
        ):
            raise GoldenError("invalid revised motifs")
        if why is None:
            why = old["owner_context"]
        if type(why) is not str or not 1 <= len(why.strip()) <= 750:
            raise GoldenError("invalid revised personal meaning note")
        if old["motifs"] == list(motifs) and old["owner_context"] == why:
            return False
        with self.db:
            self.db.execute("""
                UPDATE works SET motifs_json=?, owner_context=?
                WHERE entry_id=?
            """, (json.dumps(list(motifs),ensure_ascii=False),why,entry_id))
            self.db.execute("""
                INSERT INTO audit(event_name,entry_id,user_selection_origin,created_at)
                VALUES('owner_revised',?,?,?)
            """, (entry_id, SOURCES[1], _utc()))
        return True

    def connections(self, *, limit=100, scan_cap=300):
        """Reviewable candidate pairs. Bound O(n²) over sampled Gold works.

        Explicitly report when the cap excludes works rather than claiming
        to compare the entire library. A later offline graph index can
        replace this intentionally conservative algorithm.
        """
        if type(limit) is not int or not 1 <= limit <= 250:
            raise GoldenError("bad connection limit")
        if type(scan_cap) is not int or not 2 <= scan_cap <= 300:
            raise GoldenError("connection scan cap must be 2..300")
        total = self.db.execute("SELECT COUNT(*) FROM works").fetchone()[0]
        rows = self.catalog(limit=scan_cap)
        links = []
        for i, a in enumerate(rows):
            for b in rows[i+1:]:
                shared = sorted(set(a["motifs"]) & set(b["motifs"]))
                if not shared:
                    continue
                links.append({
                    "left": a["entry_id"], "right": b["entry_id"],
                    "shared_curated_motifs": shared,
                    "strength": len(shared),
                    "method": "original_editorial_keyword_overlap",
                    "status": "tulkinnallinen_yhteys_ei_todistettu",
                    "psychiatric_inference": False,
                    "not_an_estimate_of_user_personality": True,
                })
        links.sort(key=lambda x: (-x["strength"], x["left"], x["right"]))
        return {
            "kind": "klone-golden-connection-map-v1",
            "connections": links[:limit],
            "scanned_work_count": len(rows),
            "total_selected_works": total,
            "partial_scan": total > len(rows),
            "candidate_pairs_with_shared_tags": len(links),
            "truncated_results": len(links) > limit,
            "member_preference_inference_without_consent": False,
            "model_api_calls": 0, "core_memory_write": False,
        }

    def status(self):
        count = self.db.execute("SELECT COUNT(*) FROM works").fetchone()[0]
        audit_count = self.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        return {
            "kind": CANON_VERSION,
            "gold_selected_works": count,
            "owner_selection_audit_events": audit_count,
            "explicit_selection_provenance_receipts": audit_count,
            "digital_fulltexts_archived": 0,
            "copyrighted_books_mirrored": False,
            "selected_means_personal_significance_not_scientific_authority": True,
            "user_profiler_enabled": False,
            "private_memory_read": False,
            "core_memory_write": False, "model_api_calls": 0,
            "sandbox_separation": True,
        }


def blueprint():
    return {
        "kind": CANON_VERSION, "canonical_items_seeded": 2,
        "media_types_supported": list(TYPES),
        "motif_linking": "transparent_editorial_overlap_not_user_diagnosis",
        "owner_control": "only explicitly selected items become gold",
        "private_personal_profile": "disabled_unless_separate_granular_consent",
        "collection_policy": "no_fulltext_or_mass_ingestion_without_rights",
        "pi_ti_hkal_part_ii_links": True,
        "scientific_truth_verified": False, "core_memory_write": False,
        "model_api_calls": 0,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description="KLONE Kultakantiset – omat valinnat")
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("plan", "status", "catalog", "connections", "research"):
        sub.add_parser(name)
    add = sub.add_parser("add")
    add.add_argument("--entry-id", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--type", choices=TYPES, required=True)
    add.add_argument("--creator", default="Omistajan valitsema teos")
    add.add_argument("--year", type=int, default=0)
    add.add_argument("--motifs", required=True)
    add.add_argument("--why", required=True)
    add.add_argument("--url", default="owner://no-source-link")
    add.add_argument("--owner-confirmed", action="store_true")
    srch = sub.add_parser("search")
    srch.add_argument("query")
    revise = sub.add_parser("revise")
    revise.add_argument("--entry-id", required=True)
    revise.add_argument("--motifs")
    revise.add_argument("--why")
    revise.add_argument("--owner-confirmed", action="store_true")
    remove = sub.add_parser("remove")
    remove.add_argument("--entry-id", required=True)
    remove.add_argument("--owner-confirmed", action="store_true")
    args = p.parse_args(argv)
    try:
        if args.command == "plan":
            data = blueprint()
        else:
            with GoldenLibrary(args.root) as db:
                if args.command == "status": data = db.status()
                elif args.command == "catalog": data = db.catalog()
                elif args.command == "connections": data = db.connections()
                elif args.command == "search": data = db.search(args.query)
                elif args.command == "revise":
                    revised_motifs = (
                        [x.strip().lower() for x in args.motifs.split(",")]
                        if args.motifs is not None else None
                    )
                    data = {"revised": db.revise(
                        args.entry_id, motifs=revised_motifs,
                        why=args.why, owner_confirmed=args.owner_confirmed
                    ), "status": db.status()}
                elif args.command == "research":
                    from .golden_research_bridge import research_questions
                    data = research_questions(db)
                elif args.command == "remove":
                    data = {"unselected": db.remove(
                        args.entry_id, owner_confirmed=args.owner_confirmed
                    ), "status": db.status()}
                else:
                    if not args.owner_confirmed:
                        raise GoldenError("adding a Gold item requires explicit owner confirmation")
                    item = {
                        "entry_id": args.entry_id, "title": args.title,
                        "author": args.creator, "publication_year": args.year,
                        "type": args.type,
                        "motifs": [x.strip().lower() for x in args.motifs.split(",")],
                        "owner_context": args.why,
                        "original_url": args.url,
                        "rights_note": "User selected; verify media rights per item",
                        "digital_access": "metadata_only_rights_unchecked",
                        "source_note": "owner_explicit_cli"
                    }
                    data = {"inserted": db.add(
                        item, selection_source=SOURCES[1]), "status": db.status()}
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except (GoldenError, sqlite3.Error) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
