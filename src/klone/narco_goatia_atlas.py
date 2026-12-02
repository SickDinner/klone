"""KLONE Narco Goatia: Finnish psychonautics and Jung research atlas.

Offline by default. This is a separate PUBLIC metadata / research-index DB,
not medical advice, clinical truth, Memory Core or an agent's authority.
PsychonautWiki category discovery imports TITLE/ID/category/link metadata,
not substance doses, recipes, article copies or Erowid reports.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import quote, urlsplit, urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import URLError, HTTPError
import uuid

from .council72 import catalog
from .evidence_io import checked_path
from .narco_goatia_topics import (
    ALTERED_STATES, COUNCIL_RING_LENSES, EVIDENCE_LEVELS,
    JUNG_CONCEPTS, KIND_ORDER, LICENSE_CHOICES, RESEARCH_LEADS,
    SOURCES, SUBSTANCES, SUBSTANCE_FAMILIES,
    PSYCHONAUTWIKI_EXACT_IDENTITIES, VERSION, blueprint,
)

DB_NAME = "narco_goatia.sqlite3"
MAX_QUERIES_PER_RUN = 8
API_PAGE_CAP = 50
ROOT_CATEGORIES = {
    "substanssi": "Category:Substance",
    "subjektiivinen_vaikutus": "Category:Effect",
}
API_ENDPOINT = "https://psychonautwiki.org/w/api.php"
CONTACT = "https://github.com/SickDinner/klone"
MAX_CATEGORY_DEPTH = 3
MAX_CATEGORIES = 1800
MAX_INDEX_ROWS = 150_000
MAX_TITLE_CHARS = 220
MAX_QUERY_CHARS = 180
MAX_SUMMARY_CHARS = 2500
DB_BUDGET_MB = 256
ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{1,130}$")
SEARCH_WORDS = re.compile(r"(?u)[^\W_]{2,}", re.UNICODE)


class NarcoAtlasError(ValueError):
    pass


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("utf-8")).hexdigest()


def _slug(label):
    import unicodedata
    if type(label) is not str or len(label) > MAX_TITLE_CHARS:
        raise NarcoAtlasError("invalid index entry title")
    plain = unicodedata.normalize("NFKD", label).encode(
        "ascii", "ignore"
    ).decode("ascii").lower()
    result = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if len(result) < 2:
        # Some purely non-ASCII names need stable synthetic identifiers.
        result = "entry-" + sha256(label.encode("utf-8")).hexdigest()[:18]
    return result[:120]


def _safe_source_url(source_id, url):
    if type(url) is not str or len(url) > 1024:
        raise NarcoAtlasError("source URL invalid")
    split = urlsplit(url)
    if (split.scheme != "https" or split.username or split.password or
        split.port is not None or not split.hostname or
        split.fragment and len(split.fragment) > 100):
        raise NarcoAtlasError("source URL must be safe HTTPS")
    host = split.hostname.lower()
    allowed = {
        "psychonautwiki": {"psychonautwiki.org", "en.psychonautwiki.org",
                           "m.psychonautwiki.org"},
        "erowid": {"www.erowid.org", "erowid.org"},
        "jung_bibliography": {"press.princeton.edu"},
        "pubmed": {"pubmed.ncbi.nlm.nih.gov", "doi.org", "www.bmj.com",
                   "pmc.ncbi.nlm.nih.gov", "academic.oup.com"},
        "wikipedia": {"fi.wikipedia.org", "en.wikipedia.org",
                      "sv.wikipedia.org", "no.wikipedia.org"},
        "narco_goatia_editorial": {"github.com"},
    }
    if host not in allowed.get(source_id, set()):
        raise NarcoAtlasError("source URL does not match allowed provider")
    return url


def _fts_query(q):
    if type(q) is not str or not 2 <= len(q.strip()) <= MAX_QUERY_CHARS:
        raise NarcoAtlasError("Finnish search query must be 2..180 characters")
    words = SEARCH_WORDS.findall(q.lower())[:10]
    if not words:
        raise NarcoAtlasError("query has no indexable terms")
    return " AND ".join('"' + x.replace('"', '') + '"' for x in words)


def _assert_public_entity(entry):
    if (entry["kind"] not in KIND_ORDER or
        entry["evidence_status"] not in EVIDENCE_LEVELS or
        entry["translation_state"] not in (
            "oma_suomenkielinen", "kaannos_odottaa", "kaannos_tarkistettu"
        )):
        raise NarcoAtlasError("invalid type, evidence or translation state")
    for field in ("entry_id", "title_original", "title_fi", "summary_fi"):
        if type(entry[field]) is not str:
            raise NarcoAtlasError("invalid entry field")
    if (not ID_RE.fullmatch(entry["entry_id"])
        or len(entry["title_original"]) > MAX_TITLE_CHARS
        or len(entry["title_fi"]) > MAX_TITLE_CHARS
        or len(entry["summary_fi"]) > MAX_SUMMARY_CHARS):
        raise NarcoAtlasError("entry outside strict length caps")


class NarcoAtlas:
    def __init__(self, root=None, *, max_mb=DB_BUDGET_MB,
                 read_only=False):
        if type(max_mb) is not int or not 8 <= max_mb <= 8192:
            raise NarcoAtlasError("database budget must be 8..8192 MB")
        self.root = checked_path(Path(
            root or Path.home() / "klone-var/narco-goatia"
        ).expanduser().absolute())
        if read_only and not self.root.is_dir():
            raise NarcoAtlasError("Narco Goatia has not been initialized")
        if not read_only:
            self.root.mkdir(parents=True, exist_ok=True)
        self.path = checked_path(self.root / DB_NAME)
        self.max_bytes = max_mb * 1024 * 1024
        self.read_only = read_only
        if read_only:
            if not self.path.is_file():
                raise NarcoAtlasError("Narco Goatia database missing")
            # A real SQLite read-only connection: GET cannot seed,
            # rewrite, create tables, update the journal or mutate state.
            database_uri = "file:" + quote(str(self.path), safe="/") + "?mode=ro"
            self.db = sqlite3.connect(database_uri, timeout=15, uri=True)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA busy_timeout=15000")
            self.fts = bool(self.db.execute(
                "SELECT count(*) FROM sqlite_master "
                "WHERE type='table' AND name='narco_fts'"
            ).fetchone()[0])
            return
        self.db = sqlite3.connect(str(self.path), timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=15000")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS providers (
            source_id TEXT PRIMARY KEY, title TEXT NOT NULL,
            official_url TEXT NOT NULL, license_policy TEXT NOT NULL,
            reuse_policy TEXT NOT NULL, collector TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS entries (
            entry_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            title_original TEXT NOT NULL,
            title_fi TEXT NOT NULL,
            summary_fi TEXT NOT NULL,
            domain TEXT NOT NULL,
            evidence_status TEXT NOT NULL,
            translation_state TEXT NOT NULL,
            origin TEXT NOT NULL,
            created_at TEXT NOT NULL,
            revised_at TEXT NOT NULL,
            public_unverified INTEGER NOT NULL DEFAULT 1
        );
        CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
        CREATE TABLE IF NOT EXISTS links (
            entry_id TEXT NOT NULL REFERENCES entries(entry_id),
            source_id TEXT NOT NULL REFERENCES providers(source_id),
            source_url TEXT NOT NULL,
            source_page_id INTEGER,
            source_revision_id INTEGER,
            source_license TEXT NOT NULL,
            permission_state TEXT NOT NULL,
            link_reason TEXT NOT NULL,
            PRIMARY KEY(entry_id,source_id,source_url)
        );
        CREATE TABLE IF NOT EXISTS concepts (
            source_id TEXT NOT NULL REFERENCES entries(entry_id),
            target_id TEXT NOT NULL REFERENCES entries(entry_id),
            relation TEXT NOT NULL,
            evidence_status TEXT NOT NULL,
            PRIMARY KEY(source_id,target_id,relation)
        );
        CREATE TABLE IF NOT EXISTS category_jobs (
            kind TEXT NOT NULL,
            category TEXT NOT NULL,
            depth INTEGER NOT NULL,
            next_continue TEXT,
            is_complete INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(kind,category)
        );
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY,
            event TEXT NOT NULL,
            outcome TEXT NOT NULL,
            timestamp TEXT NOT NULL
        );
        """)
        self.fts = True
        try:
            self.db.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS narco_fts USING fts5(
                    entry_id UNINDEXED, title_original, title_fi,
                    summary_fi, tokenize='unicode61 remove_diacritics 2'
                )
            """)
        except sqlite3.OperationalError as exc:
            if "fts5" not in str(exc).lower():
                raise
            self.fts = False
        with self.db:
            for source in SOURCES:
                self.db.execute("""
                    INSERT OR IGNORE INTO providers
                    VALUES (?,?,?,?,?,?)
                """, (source["id"], source["name"], source["url"],
                      source["rights"], source["reuse"],
                      source["collector"]))
        self.seed()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.db.close()

    def disk_bytes(self):
        return sum(
            p.stat().st_size for p in (
                self.path,
                Path(str(self.path) + "-wal"),
                Path(str(self.path) + "-shm")
            ) if p.exists()
        )

    def _index(self, entry):
        if self.fts:
            self.db.execute("DELETE FROM narco_fts WHERE entry_id=?",
                            (entry["entry_id"],))
            self.db.execute("""
                INSERT INTO narco_fts(entry_id,title_original,title_fi,summary_fi)
                VALUES (?,?,?,?)
            """, (entry["entry_id"], entry["title_original"],
                  entry["title_fi"], entry["summary_fi"]))

    def insert(self, entry, *, replace_existing=False):
        _assert_public_entity(entry)
        if self.disk_bytes() > self.max_bytes:
            raise NarcoAtlasError("Narco Goatia disk soft limit exceeded")
        with self.db:
            old = self.db.execute(
                "SELECT origin,translation_state FROM entries WHERE entry_id=?",
                (entry["entry_id"],)
            ).fetchone()
            if old:
                if not replace_existing:
                    return "exists"
                if old["translation_state"] == "kaannos_tarkistettu" and (
                        entry["translation_state"] != "kaannos_tarkistettu"):
                    raise NarcoAtlasError("verified Finnish translation cannot be downgraded")
            now = _utc()
            self.db.execute("""
                INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(entry_id) DO UPDATE SET
                    kind=excluded.kind,
                    title_original=excluded.title_original,
                    title_fi=excluded.title_fi,
                    summary_fi=excluded.summary_fi,
                    domain=excluded.domain,
                    evidence_status=excluded.evidence_status,
                    translation_state=excluded.translation_state,
                    origin=excluded.origin,
                    revised_at=excluded.revised_at
            """, (entry["entry_id"], entry["kind"],
                  entry["title_original"], entry["title_fi"],
                  entry["summary_fi"], entry["domain"],
                  entry["evidence_status"], entry["translation_state"],
                  entry["origin"], now, now, 1))
            self._index(entry)
        return "updated" if old else "inserted"

    def link(self, *, entry_id, source_id, url, page_id=None,
             revision_id=None, reason="source_reference"):
        sources = {x["id"]: x for x in SOURCES}
        if source_id not in sources:
            raise NarcoAtlasError("unknown source provider")
        _safe_source_url(source_id, url)
        if (page_id is not None and
            (type(page_id) is not int or page_id <= 0)):
            raise NarcoAtlasError("invalid public page ID")
        if (revision_id is not None and
            (type(revision_id) is not int or revision_id <= 0)):
            raise NarcoAtlasError("invalid revision ID")
        source = sources[source_id]
        if type(reason) is not str or len(reason) > 200:
            raise NarcoAtlasError("invalid link provenance")
        permission = ("link_only_permission_required" if source_id == "erowid"
                      else "metadata_reference_no_fulltext")
        with self.db:
            self.db.execute("""
                INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?,?,?)
            """, (entry_id, source_id, url, page_id, revision_id,
                  source["rights"], permission, reason))
        return permission

    def seed(self):
        # Idempotent editorial Finnish original material, not licensed
        # translations of source webpages.
        for group_id, fi, english in SUBSTANCE_FAMILIES:
            eid = "perhe-" + group_id
            self.insert({
                "entry_id": eid, "kind": "kasitteet",
                "title_fi": fi, "title_original": english,
                "summary_fi": "Psykoaktiivisten aineiden luokittelun tutkimuksellinen hakukäsite. Luokitus ei yksin kerro turvallisuudesta tai yksilöllisistä vaikutuksista.",
                "domain": "farmakologia",
                "evidence_status": "alkuperaislahde_tarkistamatta",
                "translation_state": "oma_suomenkielinen",
                "origin": "curated_editorial",
            })
        for slug, title, group in SUBSTANCES:
            eid = "aine-" + slug
            self.insert({
                "entry_id": eid, "kind": "substanssi",
                "title_original": title, "title_fi": title,
                "summary_fi": "Suomenkielisen vertailevan tutkimushakemiston alustava merkintä. Vaikutuksia, yhteisvaikutuksia, terveysriskejä tai oikeudellista tilaa ei ole vahvistettu tästä merkinnästä.",
                "domain": group, "evidence_status": "alkuperaislahde_tarkistamatta",
                "translation_state": "oma_suomenkielinen",
                "origin": "curated_editorial",
            })
            self.relate(eid, "perhe-" + group, "kuuluu_luokkaan")
        for slug, fi, original, summary, evidence in JUNG_CONCEPTS:
            self.insert({
                "entry_id": slug, "kind": "jung_kasite",
                "title_fi": fi, "title_original": original,
                "summary_fi": summary, "domain": "analyyttinen_psykologia",
                "evidence_status": evidence,
                "translation_state": "oma_suomenkielinen",
                "origin": "original_finnish_interpretation",
            })
            self.link(
                entry_id=slug, source_id="jung_bibliography",
                url="https://press.princeton.edu/collected-works/collected-c-g-jung",
                reason="bibliographic_entry_only_not_quotation",
            )
        for slug, fi, original, summary in ALTERED_STATES:
            eid = "tila-" + slug
            self.insert({
                "entry_id": eid, "kind": "tajunnantila",
                "title_fi": fi, "title_original": original,
                "summary_fi": summary, "domain": "fenomenologia_ja_neurotiede",
                "evidence_status": "alkuperaislahde_tarkistamatta",
                "translation_state": "oma_suomenkielinen",
                "origin": "curated_editorial",
            })
        for study in RESEARCH_LEADS:
            eid = "tutkimus-" + study["id"]
            self.insert({
                "entry_id": eid, "kind": "tutkimus",
                "title_fi": study["title_fi"],
                "title_original": study["title_original"],
                "summary_fi": study["limitations"],
                "domain": str(study["year"]),
                "evidence_status": study["evidence"],
                "translation_state": "oma_suomenkielinen",
                "origin": "bibliographic_lead_not_fulltext",
            })
            self.link(entry_id=eid, source_id=study["source"],
                      url=study["uri"], reason="public_bibliography_lead")
            for key in study["topics"]:
                target = key if key.startswith("jung-") else (
                    "aine-" + key if key in {x[0] for x in SUBSTANCES} else
                    "perhe-" + key if key in {x[0] for x in SUBSTANCE_FAMILIES}
                    else "tila-" + key if key in {x[0] for x in ALTERED_STATES}
                    else None
                )
                if target:
                    self.relate(eid, target, "tutkimus_aiheesta")
        for kind, name in ROOT_CATEGORIES.items():
            with self.db:
                self.db.execute("""
                    INSERT OR IGNORE INTO category_jobs
                    (kind,category,depth) VALUES(?,?,0)
                """, (kind, name))

    def relate(self, source_id, target_id, relation):
        if (source_id == target_id or type(relation) is not str or
            not re.fullmatch(r"[a-z_]{3,48}", relation)):
            raise NarcoAtlasError("invalid concept relation")
        with self.db:
            self.db.execute("""
                INSERT OR IGNORE INTO concepts VALUES(?,?,?,?)
            """, (source_id, target_id, relation,
                  "alkuperaislahde_tarkistamatta"))

    def get(self, entry_id):
        row = self.db.execute(
            "SELECT * FROM entries WHERE entry_id=?", (entry_id,)
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["sources"] = [dict(x) for x in self.db.execute(
            "SELECT * FROM links WHERE entry_id=? ORDER BY source_id",
            (entry_id,)
        )]
        result["relations"] = [dict(x) for x in self.db.execute(
            "SELECT target_id,relation,evidence_status FROM concepts "
            "WHERE source_id=? ORDER BY target_id", (entry_id,)
        )]
        return result

    def search(self, query, *, kind=None, limit=15):
        if kind is not None and kind not in KIND_ORDER:
            raise NarcoAtlasError("invalid category filter")
        if type(limit) is not int or not 1 <= limit <= 50:
            raise NarcoAtlasError("limit out of range")
        q = _fts_query(query)
        if self.fts:
            sql = ("SELECT e.* FROM narco_fts AS f "
                   "JOIN entries AS e ON e.entry_id=f.entry_id "
                   "WHERE narco_fts MATCH ? ")
            args = [q]
        else:
            words = SEARCH_WORDS.findall(query.lower())[:8]
            sql = "SELECT e.* FROM entries AS e WHERE (" + " AND ".join(
                "(lower(title_fi) LIKE ? OR lower(title_original) LIKE ?)"
                for _ in words
            ) + ") "
            args = []
            for word in words:
                args.extend(["%" + word + "%", "%" + word + "%"])
        if kind:
            sql += "AND e.kind=? "
            args.append(kind)
        sql += "ORDER BY e.title_fi, e.entry_id LIMIT ?"
        args.append(limit)
        return {
            "kind": "narco-goatia-search-v1",
            "query": query, "filtered_kind": kind,
            "results": [self.get(row["entry_id"]) for row
                        in self.db.execute(sql, args).fetchall()],
            "source_material_verified": False,
            "public_retrieval_only": True, "model_api_calls": 0,
            "main_memory_write": False,
        }

    def list_entries(self, *, kind=None, limit=100, offset=0):
        if kind is not None and kind not in KIND_ORDER:
            raise NarcoAtlasError("invalid category filter")
        if (type(limit) is not int or not 1 <= limit <= 500 or
            type(offset) is not int or not 0 <= offset <= 200_000):
            raise NarcoAtlasError("invalid pagination")
        sql = "SELECT entry_id FROM entries"
        args = []
        if kind:
            sql += " WHERE kind=?"
            args.append(kind)
        sql += " ORDER BY title_fi,entry_id LIMIT ? OFFSET ?"
        args.extend([limit, offset])
        return {
            "kind": "narco-goatia-entries-v1",
            "entries": [self.get(r[0]) for r in self.db.execute(sql,args)],
            "limit": limit, "offset": offset, "filtered_kind": kind,
            "model_api_calls": 0, "main_memory_write": False,
        }

    def status(self):
        counts = dict(self.db.execute(
            "SELECT kind,count(*) FROM entries GROUP BY kind"
        ))
        pending = self.db.execute(
            "SELECT count(*) FROM entries WHERE translation_state='kaannos_odottaa'"
        ).fetchone()[0]
        categories_pending = self.db.execute(
            "SELECT count(*) FROM category_jobs WHERE is_complete=0"
        ).fetchone()[0]
        categories_done = self.db.execute(
            "SELECT count(*) FROM category_jobs WHERE is_complete=1"
        ).fetchone()[0]
        return {
            "kind": VERSION,
            "distinct_entries": sum(counts.values()),
            "entry_counts": counts,
            "source_registry": len(SOURCES),
            "translation_pending": pending,
            "pending_source_category_jobs": categories_pending,
            "completed_source_category_jobs": categories_done,
            "indexed_psychonautwiki_pages": self.db.execute(
                "SELECT count(DISTINCT entry_id) FROM links "
                "WHERE source_id='psychonautwiki'"
            ).fetchone()[0],
            "erowid_content_archived": False,
            "licensed_text_translated_total": self.db.execute(
                "SELECT count(*) FROM entries "
                "WHERE translation_state='kaannos_tarkistettu'"
            ).fetchone()[0],
            "sqlite_fts5": self.fts,
            "disk_bytes": self.disk_bytes(),
            "disk_soft_budget_bytes": self.max_bytes,
            "council_ring_views": len(COUNCIL_RING_LENSES),
            "council_role_profiles": len(catalog()["members"]),
            "user_private_journal_collected": False,
            "full_site_mirrors_completed": False,
            "verified_scientific_truth": False,
            "model_api_calls": 0,
            "main_memory_write": False,
        }

    def review_translation(self, entry_id, *, title_fi, summary_fi,
                           reviewer, source_revision_url=None):
        """Human-reviewed original Finnish summary; never a model command."""
        entry = self.get(entry_id)
        if entry is None:
            raise NarcoAtlasError("translation target not indexed")
        if (type(title_fi) is not str or not 3 <= len(title_fi.strip()) <= 220
            or type(summary_fi) is not str
            or not 10 <= len(summary_fi.strip()) <= MAX_SUMMARY_CHARS
            or type(reviewer) is not str or
            not 3 <= len(reviewer.strip()) <= 100):
            raise NarcoAtlasError("review requires bounded Finnish title, summary and reviewer")
        if entry["origin"] != "psychonautwiki_category_metadata":
            raise NarcoAtlasError("translate only indexed public wiki metadata here")
        edited = {
            "entry_id": entry_id, "kind": entry["kind"],
            "title_original": entry["title_original"],
            "title_fi": title_fi.strip(), "summary_fi": summary_fi.strip(),
            "domain": entry["domain"],
            "evidence_status": entry["evidence_status"],
            "translation_state": "kaannos_tarkistettu",
            "origin": "reviewed_finnish_original_summary",
        }
        # The approved Finnish summary is original editorial writing:
        # never bulk-copy source article or personal Erowid reports.
        self.insert(edited, replace_existing=True)
        with self.db:
            self.db.execute(
                "INSERT INTO activity(event,outcome,timestamp) VALUES(?,?,?)",
                ("editor_review:" + entry_id, "reviewer:" + reviewer[:70],
                 _utc())
            )
        return self.get(entry_id)

    def category_job(self, kind):
        if kind not in ROOT_CATEGORIES:
            raise NarcoAtlasError("unsupported indexing category")
        return self.db.execute("""
            SELECT * FROM category_jobs WHERE kind=? AND is_complete=0
            ORDER BY depth, category LIMIT 1
        """, (kind,)).fetchone()

    def integrate_category_response(self, *, kind, category, payload):
        """Ingest PUBLIC page-title metadata only, never article fulltext."""
        job = self.db.execute("""
            SELECT * FROM category_jobs WHERE kind=? AND category=?
        """, (kind, category)).fetchone()
        if job is None or job["is_complete"]:
            raise NarcoAtlasError("source category not queued or already complete")
        if type(payload) is not dict or "error" in payload:
            raise NarcoAtlasError("invalid PsychonautWiki API response")
        raw = payload.get("query", {}).get("categorymembers", [])
        if type(raw) is not list or len(raw) > API_PAGE_CAP:
            raise NarcoAtlasError("invalid category response page count")
        cont = payload.get("continue", {}).get("cmcontinue")
        if cont is not None and (type(cont) is not str or len(cont) > 750):
            raise NarcoAtlasError("invalid MediaWiki continuation")
        incoming = []
        children = []
        for obj in raw:
            if type(obj) is not dict or type(obj.get("title")) is not str:
                raise NarcoAtlasError("invalid Wikimedia category member")
            title = obj["title"]
            if not 1 <= len(title) <= MAX_TITLE_CHARS:
                raise NarcoAtlasError("category entry title outside cap")
            ns = obj.get("ns")
            pid = obj.get("pageid")
            if type(pid) is not int or pid <= 0:
                raise NarcoAtlasError("invalid source page ID")
            if ns == 14:
                if (title.startswith("Category:") and
                    job["depth"] < MAX_CATEGORY_DEPTH):
                    children.append(title)
            elif ns == 0:
                incoming.append((pid,title))
            else:
                continue
        if self.db.execute("SELECT count(*) FROM entries").fetchone()[0] + len(incoming) > MAX_INDEX_ROWS:
            raise NarcoAtlasError("index hard cap reached")
        if (self.db.execute(
            "SELECT count(*) FROM category_jobs"
        ).fetchone()[0] + len(children)) > MAX_CATEGORIES:
            raise NarcoAtlasError("category recursion cap reached")
        new_items = 0
        linked_curated = 0
        for pid,title in incoming:
            exact_identity = (PSYCHONAUTWIKI_EXACT_IDENTITIES.get(title)
                              if kind == "substanssi" else None)
            curated_id = "aine-" + exact_identity if exact_identity else None
            if curated_id and self.get(curated_id):
                # Exact-name same substance: attach public source without
                # duplicating a Finnish editorial entry. Stereo-isomers,
                # analogues, salts and botanicals never auto-merge.
                eid = curated_id
                linked_curated += 1
            else:
                eid = "pw-" + kind.replace("_", "-") + "-" + str(pid)
                status = self.insert({
                    "entry_id": eid, "kind": kind,
                    "title_original": title,
                    "title_fi": title,  # NOT falsely presented as translation.
                    "summary_fi": "",
                    "domain": "psychonautwiki_category_index",
                    "evidence_status": "alkuperaislahde_tarkistamatta",
                    "translation_state": "kaannos_odottaa",
                    "origin": "psychonautwiki_category_metadata",
                })
                new_items += (status == "inserted")
            self.link(entry_id=eid, source_id="psychonautwiki",
                      url="https://psychonautwiki.org/wiki/" +
                      quote(title.replace(" ", "_"), safe="()_-"),
                      page_id=pid,
                      reason="category_listing_title_not_checked_article")
        with self.db:
            for child in children:
                self.db.execute("""
                    INSERT OR IGNORE INTO category_jobs(kind,category,depth)
                    VALUES(?,?,?)
                """, (kind, child, job["depth"]+1))
            self.db.execute("""
                UPDATE category_jobs SET next_continue=?,is_complete=?
                WHERE kind=? AND category=?
            """, (cont, int(cont is None), kind, category))
        return {
            "category": category, "kind": kind,
            "new_metadata_titles": new_items,
            "linked_existing_curated_substances": linked_curated,
            "subcategories_seen": len(children),
            "more_pages_in_category": cont is not None,
            "full_article_text_copied": False,
            "erowid_content_copied": False,
        }


def _category_request(kind, category, cursor, *, user_agent, timeout=25):
    """One bounded API request; no arbitrary URLs or redirect-following."""
    if kind not in ROOT_CATEGORIES or type(category) is not str or not (
            category.startswith("Category:") and len(category) < 220):
        raise NarcoAtlasError("invalid category request")
    if type(user_agent) is not str or not (
            20 <= len(user_agent) <= 250 and
            ("https://" in user_agent or "@" in user_agent)):
        raise NarcoAtlasError("public contactable User-Agent required")
    params = {
        "action": "query", "format": "json", "formatversion": "2",
        "list": "categorymembers", "cmtitle": category,
        "cmtype": "page|subcat", "cmlimit": str(API_PAGE_CAP),
        "maxlag": "5",
    }
    if cursor:
        params["cmcontinue"] = cursor
    url = API_ENDPOINT + "?" + urlencode(params)
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise NarcoAtlasError("unexpected external redirect refused")
    opener = build_opener(NoRedirect())
    try:
        with opener.open(Request(url, headers={
            "User-Agent": user_agent, "Accept": "application/json"
        }), timeout=timeout) as response:
            if response.status != 200:
                raise NarcoAtlasError("PsychonautWiki non-200 status")
            raw = response.read(700_001)
    except HTTPError as exc:
        raise NarcoAtlasError(
            f"PsychonautWiki HTTP {exc.code}; stopped with no automatic retry"
        ) from None
    except (URLError, TimeoutError, OSError):
        raise NarcoAtlasError("PsychonautWiki unreachable; no retries") from None
    if len(raw) > 700_000:
        raise NarcoAtlasError("PsychonautWiki response too large")
    try:
        return json.loads(raw)
    except ValueError:
        raise NarcoAtlasError("PsychonautWiki response was not JSON") from None


def collect_category_index(atlas, *, kind, requests, delay=2.0,
                           user_agent, sender=None):
    if kind not in ROOT_CATEGORIES or type(requests) is not int or not (
            1 <= requests <= MAX_QUERIES_PER_RUN):
        raise NarcoAtlasError("only bounded, allowlisted index collection")
    if type(delay) not in (int,float) or not 1.5 <= delay <= 60:
        raise NarcoAtlasError("polite delay must be at least 1.5 seconds")
    sender = sender or _category_request
    actions = []
    for index in range(requests):
        job = atlas.category_job(kind)
        if job is None:
            break
        payload = sender(
            kind, job["category"], job["next_continue"],
            user_agent=user_agent,
        )
        result = atlas.integrate_category_response(
            kind=kind, category=job["category"], payload=payload
        )
        actions.append(result)
        if index+1 < requests:
            time.sleep(delay)
    return {
        "kind": "narco-goatia-source-index-collection-v1",
        "api_requests": len(actions),
        "source": "psychonautwiki",
        "scope": kind,
        "results": actions,
        "after": atlas.status(),
        "no_full_site_or_experience_mirror": True,
        "no_dose_or_production_material": True,
        "model_api_calls": 0,
        "main_memory_write": False,
    }


def council_view(atlas: NarcoAtlas, *, ring_id, question):
    if type(ring_id) is not int or ring_id not in COUNCIL_RING_LENSES:
        raise NarcoAtlasError("Council72 ring ID must be 1..9")
    members = [x for x in catalog()["members"] if x["ring"] == ring_id]
    result = atlas.search(question, limit=8)
    packet = {
        "kind": "narco-goatia-council-context-v1",
        "question": question, "ring_id": ring_id,
        "members": [{
            "member_id": x["id"], "name": x["name"],
            "task": x["task"], "founder": x["founder"],
        } for x in members],
        "disciplinary_lenses": list(COUNCIL_RING_LENSES[ring_id]),
        "source_records_unverified": [{
            "entry_id": x["entry_id"],
            "title_fi": x["title_fi"],
            "summary_fi_unverified": x["summary_fi"][:550],
            "evidence_status": x["evidence_status"],
            "source_refs": [{
                "url": l["source_url"], "source": l["source_id"],
                "copyright_permission": l["permission_state"]
            } for l in x["sources"][:2]],
        } for x in result["results"]],
        "jung_concepts_are_interpretations_not_neuroscience_proofs": True,
        "human_review_required_before_llm_promotion": True,
        "private_psychiatric_or_drug_logs_read": False,
        "model_api_calls": 0, "memory_write": False,
    }
    packet["report_sha256"] = _digest(packet)
    return packet


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Narco Goatia - suomalainen psykonautiikan tutkimusatlas"
    )
    parser.add_argument("--root", type=Path,
                        default=Path.home() / "klone-var/narco-goatia")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan")
    sub.add_parser("status")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--kind", choices=KIND_ORDER)
    s.add_argument("--limit", type=int, default=15)
    ls = sub.add_parser("list")
    ls.add_argument("--kind", choices=KIND_ORDER)
    ls.add_argument("--limit", type=int, default=50)
    ls.add_argument("--offset", type=int, default=0)
    detail = sub.add_parser("show")
    detail.add_argument("entry_id")
    council = sub.add_parser("council")
    council.add_argument("ring_id", type=int)
    council.add_argument("question")
    collect = sub.add_parser("collect")
    collect.add_argument("--allow-network", action="store_true")
    collect.add_argument("--scope", choices=tuple(ROOT_CATEGORIES), required=True)
    collect.add_argument("--requests", type=int, default=2)
    collect.add_argument("--contact", default=CONTACT)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            data = blueprint()
        else:
            with NarcoAtlas(args.root) as atlas:
                if args.command == "status":
                    data = atlas.status()
                elif args.command == "search":
                    data = atlas.search(
                        args.query, kind=args.kind, limit=args.limit)
                elif args.command == "list":
                    data = atlas.list_entries(
                        kind=args.kind, limit=args.limit, offset=args.offset)
                elif args.command == "show":
                    data = atlas.get(args.entry_id)
                    if data is None:
                        raise NarcoAtlasError("unknown atlas record")
                elif args.command == "council":
                    data = council_view(
                        atlas, ring_id=args.ring_id, question=args.question)
                else:
                    if not args.allow_network:
                        raise PermissionError("collection requires --allow-network")
                    data = collect_category_index(
                        atlas, kind=args.scope, requests=args.requests,
                        user_agent=("KLONE-NarcoGoatia/0.1 (" + args.contact
                                    + "; academic/public index only)"))
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    except (NarcoAtlasError, PermissionError, OSError,
            sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
