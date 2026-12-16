#!/usr/bin/env python3
"""Catalog discovery and incremental metadata cache for TJAPlaylister.

The Songs tree is the catalog boundary. ESE is an optional enrichment index,
and YataiDON's scores database supplies the playlist hash/official song metadata.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from tja_playlister_logic import CATEGORY_OPTIONS, OTHER_CATEGORY, classify_tja_category

from tja_playlister_integrity import (
    enrich_catalog_with_ese,
    fingerprint_file,
    is_valid_combined_hash,
    iter_tja_catalog_paths,
    load_ese_memberships,
    load_song_cache,
    parse_tja_metadata,
    path_key,
    resolve_cached_path,
)

DEFAULT_SONGS_ROOT = Path(r"I:\YataiDON-Windows\Songs")
TJA_METADATA_CACHE_VERSION = 2


class CatalogError(RuntimeError):
    pass


def find_yataidon_database(songs_root: Path) -> Path | None:
    install_root = Path(songs_root).parent
    for name in ("scores.db", "scores_gen3.db"):
        candidate = install_root / name
        if candidate.is_file():
            return candidate
    return None


def _stable_identity(song_hash: str, title: str, subtitle: str, fallback_path: str) -> str:
    if song_hash:
        raw = json.dumps([song_hash, title, subtitle], ensure_ascii=False, separators=(",", ":"))
    else:
        raw = "path:" + fallback_path.casefold()
    # A short printable identifier suitable for QML model roles.
    import hashlib
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CatalogScanner:
    """Read the installed library and reuse TJA header metadata when unchanged."""

    def __init__(self, songs_root: Path, cache_db: Path):
        self.songs_root = Path(songs_root).expanduser()
        self.cache_db = Path(cache_db).expanduser()
        self.yataidon_root = self.songs_root.parent
        self.ese_root = self.songs_root / "ESE-Version-Sorting"

    def _connect_cache(self) -> sqlite3.Connection:
        self.cache_db.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.cache_db)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS catalog_files (
                path_key TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                size INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,
                metadata_json TEXT NOT NULL
            )"""
        )
        connection.commit()
        return connection

    def scan(self) -> dict[str, Any]:
        if not self.songs_root.is_dir():
            raise CatalogError(f"Songs folder not found: {self.songs_root}")

        paths = iter_tja_catalog_paths(self.songs_root)
        db_path = find_yataidon_database(self.songs_root)
        db_records: dict[str, dict] = {}
        database_note = ""
        if db_path:
            try:
                records, _columns = load_song_cache(db_path)
                for record in records:
                    resolved = resolve_cached_path(record.get("path", ""), self.yataidon_root, self.songs_root)
                    if resolved:
                        db_records[path_key(resolved)] = record
            except Exception as exc:
                database_note = f"Could not read YataiDON cache: {exc}"
        else:
            database_note = "YataiDON scores.db not found; songs will be visible but cannot be added until hashes are available."

        connection = self._connect_cache()
        try:
            cached_rows = {
                row[0]: {"path": row[1], "size": row[2], "mtime_ns": row[3], "metadata_json": row[4]}
                for row in connection.execute(
                    "SELECT path_key, path, size, mtime_ns, metadata_json FROM catalog_files"
                )
            }
            current_keys: set[str] = set()
            parsed_count = 0
            reused_count = 0
            catalog_by_identity: dict[str, dict] = {}
            path_count = 0

            for path in paths:
                path_count += 1
                key = path_key(path)
                current_keys.add(key)
                fingerprint = fingerprint_file(path)
                cached = cached_rows.get(key)
                metadata = None
                if cached and cached["size"] == fingerprint.size and cached["mtime_ns"] == fingerprint.mtime_ns:
                    candidate = json.loads(cached["metadata_json"])
                    if candidate.get("_parser_version") == TJA_METADATA_CACHE_VERSION:
                        metadata = candidate
                        reused_count += 1
                if metadata is None:
                    metadata = parse_tja_metadata(path)
                    metadata["_parser_version"] = TJA_METADATA_CACHE_VERSION
                    parsed_count += 1
                    connection.execute(
                        """INSERT INTO catalog_files(path_key, path, size, mtime_ns, metadata_json)
                           VALUES(?, ?, ?, ?, ?)
                           ON CONFLICT(path_key) DO UPDATE SET
                             path=excluded.path, size=excluded.size,
                             mtime_ns=excluded.mtime_ns, metadata_json=excluded.metadata_json""",
                        (key, str(path), fingerprint.size, fingerprint.mtime_ns,
                         json.dumps(metadata, ensure_ascii=False)),
                    )

                db_record = db_records.get(key, {})
                db_size = db_record.get("size")
                db_size_matches = db_size is None or int(db_size) == fingerprint.size
                db_cache_stale = bool(db_record) and not db_size_matches
                # The database size is portable and can be compared directly.
                # Its mtime is a platform file-clock value and is deliberately
                # not compared with Python's Unix-based st_mtime_ns.
                song_hash = str(db_record.get("hash") or "").casefold() if db_size_matches else ""
                if not is_valid_combined_hash(song_hash):
                    song_hash = ""
                # Prefer YataiDON's cached metadata only when its file-size
                # stamp still agrees. Preserve explicit empty subtitles: those
                # are valid playlist metadata, not a reason to use the TJA raw
                # fallback value.
                if db_size_matches and db_record.get("title") is not None:
                    title = str(db_record.get("title")) or str(metadata.get("title") or path.stem)
                else:
                    title = str(metadata.get("title") or path.stem)
                if db_size_matches and db_record.get("subtitle") is not None:
                    subtitle = str(db_record.get("subtitle"))
                else:
                    subtitle = str(metadata.get("subtitle") or "")
                identity = _stable_identity(song_hash, title, subtitle, key)
                relative_song_folder = path.parent.relative_to(self.songs_root).as_posix()
                row = catalog_by_identity.get(identity)
                if row is None:
                    row = {
                        "identity": identity,
                        "hash": song_hash,
                        "title": title,
                        "subtitle": subtitle,
                        "genre": str(metadata.get("genre") or ""),
                        "category": classify_tja_category(path, self.songs_root),
                        "categories": [classify_tja_category(path, self.songs_root)],
                        "wave": str(metadata.get("wave") or ""),
                        "comment": str(metadata.get("comment_field") or ""),
                        "tja_title": str(metadata.get("title") or path.stem),
                        "tja_titles": [str(metadata.get("title") or path.stem)],
                        "file_stems": [path.stem],
                        "file_names": [path.name],
                        "comments": [value for value in [str(metadata.get("comment_field") or ""), *[str(item) for item in metadata.get("inline_comments", [])]] if value],
                        "artist_candidate": str(metadata.get("artist_candidate") or subtitle),
                        "levels": str(db_record.get("levels") or ""),
                        "path": str(path),
                        "paths": [str(path)],
                        "song_folder": relative_song_folder,
                        "song_folders": [relative_song_folder],
                        "size": fingerprint.size,
                        "mtime_ns": fingerprint.mtime_ns,
                        "last_modified": fingerprint.mtime_ns / 1_000_000_000,
                        "last_modified_text": datetime.fromtimestamp(
                            fingerprint.mtime_ns / 1_000_000_000
                        ).strftime("%Y-%m-%d %H:%M"),
                        "encoding": str(metadata.get("encoding") or ""),
                        "playlistable": bool(song_hash),
                        "db_cache_stale": db_cache_stale,
                        "duplicate_count": 1,
                        "ese_memberships": [],
                        "in_ese": False,
                    }
                    catalog_by_identity[identity] = row
                else:
                    row["paths"].append(str(path))
                    for field, alias in (("tja_titles", str(metadata.get("title") or path.stem)),
                                         ("file_stems", path.stem), ("file_names", path.name)):
                        if alias and alias not in row[field]:
                            row[field].append(alias)
                    for comment_alias in [str(metadata.get("comment_field") or ""), *[str(item) for item in metadata.get("inline_comments", [])]]:
                        if comment_alias and comment_alias not in row["comments"]:
                            row["comments"].append(comment_alias)
                    if relative_song_folder not in row["song_folders"]:
                        row["song_folders"].append(relative_song_folder)
                        row["song_folders"].sort(key=str.casefold)
                    row["duplicate_count"] = len(row["paths"])
                    local_category = classify_tja_category(path, self.songs_root)
                    if local_category != OTHER_CATEGORY:
                        if OTHER_CATEGORY in row["categories"]:
                            row["categories"].remove(OTHER_CATEGORY)
                        if local_category not in row["categories"]:
                            row["categories"].append(local_category)
                    elif not any(value != OTHER_CATEGORY for value in row["categories"]):
                        if OTHER_CATEGORY not in row["categories"]:
                            row["categories"].append(OTHER_CATEGORY)
                    row["categories"].sort(key=lambda value: CATEGORY_OPTIONS.index(value))
                    row["category"] = row["categories"][0] if row["categories"] else OTHER_CATEGORY
                    # Keep the most recent copy as the launch target. The
                    # canonical playlist identity remains the same.
                    if fingerprint.mtime_ns > row["mtime_ns"]:
                        row["path"] = str(path)
                        row["song_folder"] = relative_song_folder
                        row["wave"] = str(metadata.get("wave") or "")
                        row["size"] = fingerprint.size
                        row["mtime_ns"] = fingerprint.mtime_ns
                        row["last_modified"] = fingerprint.mtime_ns / 1_000_000_000
                        row["last_modified_text"] = datetime.fromtimestamp(
                            fingerprint.mtime_ns / 1_000_000_000
                        ).strftime("%Y-%m-%d %H:%M")
                    if not row["genre"] and metadata.get("genre"):
                        row["genre"] = str(metadata["genre"])

            removed_keys = set(cached_rows) - current_keys
            if removed_keys:
                connection.executemany(
                    "DELETE FROM catalog_files WHERE path_key = ?",
                    [(key,) for key in removed_keys],
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        catalog = list(catalog_by_identity.values())
        ese_entries = load_ese_memberships(self.ese_root) if self.ese_root.is_dir() else []
        catalog = enrich_catalog_with_ese(catalog, ese_entries)
        for row in catalog:
            memberships = row["ese_memberships"]
            row["ese_platforms"] = sorted({m["platform"] for m in memberships if m.get("platform")})
            row["ese_versions"] = sorted({m["version"] for m in memberships if m.get("version")})
            row["ese_categories"] = sorted({m["category"] for m in memberships if m.get("category")})
            row["ese_labels"] = [x for x in row["ese_platforms"][:2] + row["ese_versions"][:2] + row["ese_categories"][:2] if x]
            row["search_text"] = " ".join((
                row["title"], row["subtitle"], row["genre"], row["path"],
                " ".join(row.get("categories", [row.get("category", OTHER_CATEGORY)])),
                " ".join(row["ese_platforms"]), " ".join(row["ese_versions"]),
                " ".join(row["ese_categories"]),
            )).casefold()

        catalog.sort(key=lambda item: (item["title"].casefold(), item["subtitle"].casefold(), item["path"].casefold()))
        platforms = sorted({m["platform"] for row in catalog for m in row["ese_memberships"] if m.get("platform")})
        versions = sorted({m["version"] for row in catalog for m in row["ese_memberships"] if m.get("version")})
        # Local Taiko categories are derived from the actual Songs folder hierarchy,
        # not from ESE hash matches. Keep the dropdown fixed when a category has
        # no installed charts.
        category_counts = {label: 0 for label in CATEGORY_OPTIONS[1:]}
        for row in catalog:
            for label in row.get("categories", [OTHER_CATEGORY]):
                if label in category_counts:
                    category_counts[label] += 1
        matched_count = sum(bool(row["in_ese"]) for row in catalog)
        return {
            "songs": catalog,
            "songs_root": str(self.songs_root),
            "database": str(db_path) if db_path else "",
            "database_note": database_note,
            "tja_files": path_count,
            "logical_songs": len(catalog),
            "playlistable": sum(bool(row["playlistable"]) for row in catalog),
            "hashless": sum(not row["playlistable"] for row in catalog),
            "stale_db_cache": sum(bool(row.get("db_cache_stale")) for row in catalog),
            "ese_entries": len(ese_entries),
            "ese_matched_songs": matched_count,
            "outside_ese_songs": len(catalog) - matched_count,
            "parsed": parsed_count,
            "reused": reused_count,
            "removed_cache_entries": len(removed_keys),
            "platforms": platforms,
            "versions": versions,
            "categories": list(CATEGORY_OPTIONS[1:]),
            "category_counts": category_counts,
        }
