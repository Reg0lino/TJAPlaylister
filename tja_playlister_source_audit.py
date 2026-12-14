#!/usr/bin/env python3
"""Read-only source audit for TJAPlaylister.

Checks the ESE song_list.txt files, TJA metadata, and YataiDON song_cache.
It never edits songs, playlists, or YataiDON databases. It writes one JSON
report beside this script (or to --report).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

DEFAULT_SONGS_ROOT = Path(r"I:\YataiDON-Windows\Songs")
DEFAULT_ESE_ROOT = DEFAULT_SONGS_ROOT / "ESE-Version-Sorting"
DEFAULT_YATAIDON_ROOT = Path(r"I:\YataiDON-Windows")


def norm_text(value: str) -> str:
    return " ".join(value.casefold().split())


def read_text_file(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    for encoding in ("utf-8", "cp932", "shift_jis"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def parse_tja_header(path: Path) -> dict:
    """Read only header metadata; stop when chart note data begins."""
    text, encoding = read_text_file(path)
    fields: dict[str, str] = {}
    inline_comments: list[str] = []
    courses: list[dict[str, str]] = []
    active_course: dict[str, str] | None = None

    for original_line in text.splitlines():
        line = original_line.strip().lstrip("\ufeff")
        if not line:
            continue
        if line.upper().startswith("#START"):
            break

        body, marker, comment = line.partition("//")
        if marker and comment.strip():
            inline_comments.append(comment.strip())
        body = body.strip()
        if not body or ":" not in body:
            continue

        key, value = body.split(":", 1)
        key = key.strip().upper()
        value = value.strip()
        if key.startswith("TITLE") or key.startswith("SUBTITLE") or key == "GENRE":
            fields[key] = value
        elif key == "COURSE":
            active_course = {"course": value}
            courses.append(active_course)
        elif key == "LEVEL" and active_course is not None:
            active_course["level"] = value

    title = fields.get("TITLEEN") or fields.get("TITLE") or fields.get("TITLEJA")
    subtitle_raw = fields.get("SUBTITLEEN") or fields.get("SUBTITLE") or fields.get("SUBTITLEJA") or ""
    # Match YataiDON's TJA metadata handling: these prefixes control display
    # behavior and are removed before the subtitle is stored in song_cache.
    subtitle = subtitle_raw
    if subtitle.startswith(("++", "--")):
        subtitle = subtitle[2:]
    elif subtitle.startswith("/ "):
        subtitle = subtitle[2:]
    genre = fields.get("GENRE", "")

    # Keep language-specific values too; this is useful when we validate how
    # the ESE/YataiDON display title was selected.
    return {
        "title": title or path.stem,
        "subtitle": subtitle,
        "subtitle_raw": subtitle_raw,
        "genre": genre,
        "title_fields": {k: v for k, v in fields.items() if k.startswith("TITLE")},
        "subtitle_fields": {k: v for k, v in fields.items() if k.startswith("SUBTITLE")},
        "inline_comments": inline_comments[:8],
        "courses": courses,
        "encoding": encoding,
    }


def iter_song_list_rows(ese_root: Path):
    for list_path in sorted(ese_root.rglob("song_list.txt")):
        try:
            text, encoding = read_text_file(list_path)
        except OSError as exc:
            yield {"_error": str(exc), "_path": str(list_path)}
            continue
        for line_number, raw_line in enumerate(text.splitlines(), 1):
            line = raw_line.strip("\r\n\ufeff")
            if not line.strip():
                continue
            parts = line.split("|")
            if len(parts) < 3:
                yield {
                    "_invalid": True,
                    "_path": str(list_path),
                    "_line": line_number,
                    "_raw": line[:300],
                    "_encoding": encoding,
                }
                continue
            yield {
                "hash": parts[0].strip(),
                "title": parts[1].strip(),
                "subtitle": parts[2].strip(),
                "list_path": str(list_path),
                "list_relative": list_path.relative_to(ese_root).as_posix(),
                "line": line_number,
                "extra_fields": len(parts) - 3,
            }


def find_database(explicit: Path | None, yataidon_root: Path) -> tuple[Path | None, list[Path]]:
    if explicit:
        return (explicit if explicit.is_file() else None), []
    candidates = [yataidon_root / "scores.db", yataidon_root / "scores_gen3.db"]
    found = [p for p in candidates if p.is_file()]
    if not found:
        return None, candidates
    # scores.db is the normal/default store; caller can explicitly select
    # scores_gen3.db with --db when that is the active YataiDON database.
    preferred = next((p for p in found if p.name.lower() == "scores.db"), found[0])
    return preferred, found


def open_sqlite_readonly(path: Path) -> sqlite3.Connection:
    uri_path = quote(path.resolve().as_posix(), safe="/:\\")
    return sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True)


def combine_difficulty_hashes(values) -> str:
    """Return YataiDON's single song hash (the five difficulty hashes concatenated)."""
    return "".join(str(value or "") for value in values)


def resolve_cached_path(raw_path: str, yataidon_root: Path, songs_root: Path, db_path: Path) -> Path | None:
    """Resolve cached paths whether YataiDON stored absolute or install-relative paths."""
    raw_path = str(raw_path or "").strip()
    if not raw_path:
        return None

    stored = Path(raw_path)
    candidates = [stored]
    if not stored.is_absolute():
        candidates.extend((yataidon_root / stored, songs_root / stored, db_path.parent / stored))

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).casefold()
        if key in seen:
            continue
        seen.add(key)
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def inspect_song_cache(db_path: Path, yataidon_root: Path, songs_root: Path) -> dict:
    result: dict = {"path": str(db_path), "available": True}
    connection = open_sqlite_readonly(db_path)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        result["tables"] = sorted(tables)
        if "song_cache" not in tables:
            result["available"] = False
            result["error"] = "No song_cache table found in this database."
            return result

        columns = [row[1] for row in connection.execute("PRAGMA table_info(song_cache)")]
        result["columns"] = columns
        required = {"path", "hash_0", "hash_1", "hash_2", "hash_3", "hash_4"}
        if not required.issubset(columns):
            result["available"] = False
            result["error"] = "song_cache exists but is missing expected columns: " + ", ".join(sorted(required - set(columns)))
            return result

        optional = [name for name in ("mtime", "size", "title", "subtitle", "genre", "levels") if name in columns]
        selected = ["path", "hash_0", "hash_1", "hash_2", "hash_3", "hash_4", *optional]
        query = "SELECT " + ", ".join('"' + name + '"' for name in selected) + " FROM song_cache"
        rows = connection.execute(query).fetchall()
        records = []
        for raw in rows:
            item = dict(zip(selected, raw))
            item["path"] = str(item.get("path") or "")
            item["hash"] = combine_difficulty_hashes(item.get(f"hash_{i}") for i in range(5))
            records.append(item)

        hash_to_records: dict[str, list[dict]] = defaultdict(list)
        for item in records:
            if item["hash"]:
                hash_to_records[item["hash"]].append(item)

        missing_paths = 0
        resolved_paths = 0
        path_styles: Counter[str] = Counter()
        path_samples = []
        for item in records:
            raw_path = item["path"]
            resolved = resolve_cached_path(raw_path, yataidon_root, songs_root, db_path)
            item["resolved_path"] = str(resolved) if resolved else ""
            exists = resolved is not None
            if raw_path and exists:
                resolved_paths += 1
            elif raw_path:
                missing_paths += 1
            if re.match(r"^[A-Za-z]:[\\/]", raw_path):
                style = "windows_absolute"
            elif raw_path.startswith(("\\\\", "//")):
                style = "network_or_unc"
            elif raw_path.startswith("/"):
                style = "posix_absolute"
            elif raw_path:
                style = "relative"
            else:
                style = "empty"
            path_styles[style] += 1
            if len(path_samples) < 12:
                path_samples.append({
                    "stored_path": raw_path,
                    "path_style": style,
                    "resolved_path": str(resolved) if resolved else None,
                    "exists_after_root_resolution": exists,
                })

        result.update({
            "row_count": len(records),
            "rows_with_hash": sum(bool(r["hash"]) for r in records),
            "unique_combined_hashes": len(hash_to_records),
            "hash_collisions_multiple_paths": sum(len(v) > 1 for v in hash_to_records.values()),
            "resolved_cached_paths": resolved_paths,
            "missing_cached_paths_after_root_resolution": missing_paths,
            "cached_path_styles": dict(path_styles),
            "cached_path_samples": path_samples,
            "hash_to_records": hash_to_records,
            "sample_rows": [
                {k: v for k, v in r.items() if k not in {"hash_to_records", "resolved_path"}}
                for r in records[:5]
            ],
        })
        return result
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only source audit for TJAPlaylister")
    parser.add_argument("--songs-root", type=Path, default=DEFAULT_SONGS_ROOT)
    parser.add_argument("--ese-root", type=Path, default=DEFAULT_ESE_ROOT)
    parser.add_argument("--yataidon-root", type=Path, default=DEFAULT_YATAIDON_ROOT)
    parser.add_argument("--db", type=Path, help="Explicit active YataiDON scores.db or scores_gen3.db")
    parser.add_argument("--report", type=Path, help="JSON report destination")
    args = parser.parse_args()

    songs_root = args.songs_root
    ese_root = args.ese_root
    print("TJAPlaylister source audit (READ ONLY)")
    print("=" * 44)
    print(f"Songs root: {songs_root}")
    print(f"ESE root:   {ese_root}")

    errors = []
    if not songs_root.is_dir():
        errors.append(f"Songs root not found: {songs_root}")
    if not ese_root.is_dir():
        errors.append(f"ESE root not found: {ese_root}")
    if errors:
        for error in errors:
            print("ERROR: " + error)
        print("Pass the correct paths with --songs-root and --ese-root.")
        return 2

    rows = list(iter_song_list_rows(ese_root))
    valid_rows = [r for r in rows if "hash" in r]
    invalid_rows = [r for r in rows if r.get("_invalid") or r.get("_error")]
    unique_hashes = {r["hash"] for r in valid_rows if r["hash"]}
    lists = {r["list_relative"] for r in valid_rows}
    memberships: dict[str, set[str]] = defaultdict(set)
    per_list_seen: dict[str, set[str]] = defaultdict(set)
    duplicate_in_list = 0
    for row in valid_rows:
        h = row["hash"]
        rel = row["list_relative"]
        memberships[h].add(rel)
        if h in per_list_seen[rel]:
            duplicate_in_list += 1
        per_list_seen[rel].add(h)

    repeated_across_lists = {h: sorted(where) for h, where in memberships.items() if len(where) > 1}
    lengths = Counter(len(r["hash"]) for r in valid_rows if r["hash"])
    expected_hash_lengths = {32, 64, 96, 128, 160}
    unusual_hash_rows = [
        r for r in valid_rows
        if len(r["hash"]) not in expected_hash_lengths or not re.fullmatch(r"[0-9a-fA-F]+", r["hash"])
    ]
    print(f"\nESE index")
    print(f"  song_list.txt files:          {len(lists)}")
    print(f"  valid song entries:           {len(valid_rows):,}")
    print(f"  unique song hashes:           {len(unique_hashes):,}")
    print(f"  hashes repeated across lists: {len(repeated_across_lists):,}")
    print(f"  duplicates within one list:   {duplicate_in_list:,}")
    print(f"  malformed rows:              {len(invalid_rows):,}")
    print(f"  hash lengths:                 {dict(sorted(lengths.items()))}")
    print(f"  unusual/non-hex identifiers:  {len(unusual_hash_rows):,}")

    print("\nScanning TJA files (header metadata only)...")
    tja_paths = [p for p in songs_root.rglob("*") if p.is_file() and p.suffix.lower() == ".tja"]
    tja_paths.sort()
    tja_samples = []
    genre_counts = Counter()
    subtitle_count = 0
    inline_comment_count = 0
    encoding_counts = Counter()
    parse_failures = []
    for path in tja_paths:
        try:
            metadata = parse_tja_header(path)
            encoding_counts[metadata["encoding"]] += 1
            if metadata["genre"]:
                genre_counts[metadata["genre"]] += 1
            if metadata["subtitle"]:
                subtitle_count += 1
            if metadata["inline_comments"]:
                inline_comment_count += 1
            if len(tja_samples) < 12:
                tja_samples.append({
                    "path": str(path),
                    "title": metadata["title"],
                    "subtitle": metadata["subtitle"],
                    "subtitle_raw": metadata["subtitle_raw"],
                    "genre": metadata["genre"],
                    "title_fields": metadata["title_fields"],
                    "subtitle_fields": metadata["subtitle_fields"],
                    "inline_comments": metadata["inline_comments"],
                    "courses": metadata["courses"],
                    "encoding": metadata["encoding"],
                    "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
                })
        except Exception as exc:
            parse_failures.append({"path": str(path), "error": repr(exc)})

    print(f"  TJA files found:              {len(tja_paths):,}")
    print(f"  files with SUBTITLE:          {subtitle_count:,}")
    print(f"  files with GENRE:             {sum(genre_counts.values()):,}")
    print(f"  files with inline // comments:{inline_comment_count:,}")
    print(f"  encodings:                    {dict(encoding_counts)}")
    print(f"  parse failures:               {len(parse_failures):,}")

    db_path, db_candidates = find_database(args.db, args.yataidon_root)
    db_report = {"available": False}
    matched_hashes: set[str] = set()
    matched_rows = 0
    matched_hash_missing_paths = 0
    title_subtitle_mismatches = []
    unmatched_examples = []
    missing_matched_path_examples = []
    if db_path:
        print(f"\nYataiDON database: {db_path}")
        if len(db_candidates) > 1:
            print("  NOTE: both score databases were found; using scores.db by default.")
            print("        Pass --db scores_gen3.db if that is the active database.")
        try:
            db_report = inspect_song_cache(db_path, args.yataidon_root, songs_root)
            if db_report.get("available"):
                hash_to_records = db_report.pop("hash_to_records")
                for h in unique_hashes:
                    if h in hash_to_records:
                        matched_hashes.add(h)
                for row in valid_rows:
                    candidates = hash_to_records.get(row["hash"], [])
                    if candidates:
                        matched_rows += 1
                        existing_cache_path = any(bool(c.get("resolved_path")) for c in candidates)
                        if not existing_cache_path:
                            matched_hash_missing_paths += 1
                            if len(missing_matched_path_examples) < 12:
                                missing_matched_path_examples.append({
                                    "hash": row["hash"],
                                    "ese_title": row["title"],
                                    "ese_list": row["list_relative"],
                                    "cached_paths": [c.get("path", "") for c in candidates[:3]],
                                })
                        # This is diagnostic only: the row subtitle/title may differ
                        # based on localized metadata or older cached values.
                        candidate = candidates[0]
                        db_title = str(candidate.get("title") or "")
                        db_subtitle = str(candidate.get("subtitle") or "")
                        if row["title"] and db_title and norm_text(row["title"]) != norm_text(db_title):
                            if len(title_subtitle_mismatches) < 20:
                                title_subtitle_mismatches.append({"field": "title", "ese": row["title"], "db": db_title, "hash": row["hash"], "list": row["list_relative"]})
                        if row["subtitle"] and db_subtitle and norm_text(row["subtitle"]) != norm_text(db_subtitle):
                            if len(title_subtitle_mismatches) < 20:
                                title_subtitle_mismatches.append({"field": "subtitle", "ese": row["subtitle"], "db": db_subtitle, "hash": row["hash"], "list": row["list_relative"]})
                    elif len(unmatched_examples) < 25:
                        unmatched_examples.append({"hash": row["hash"], "title": row["title"], "subtitle": row["subtitle"], "list": row["list_relative"]})
                print(f"  song_cache rows:              {db_report.get('row_count', 0):,}")
                print(f"  rows with combined hash:      {db_report.get('rows_with_hash', 0):,}")
                print(f"  unique combined hashes:      {db_report.get('unique_combined_hashes', 0):,}")
                print(f"  ESE hashes matched:           {len(matched_hashes):,} / {len(unique_hashes):,}")
                print(f"  ESE rows matched:             {matched_rows:,} / {len(valid_rows):,}")
                print(f"  matched hashes w/ missing path:{matched_hash_missing_paths:,}")
                print(f"  cached paths resolved:        {db_report.get('resolved_cached_paths', 0):,} / {db_report.get('row_count', 0):,}")
                print(f"  paths unresolved after roots: {db_report.get('missing_cached_paths_after_root_resolution', 0):,}")
                print(f"  cache path formats:           {db_report.get('cached_path_styles', {})}")
                for sample in db_report.get("cached_path_samples", [])[:5]:
                    print(f"    PATH SAMPLE [{sample['path_style']}, resolved={sample['exists_after_root_resolution']}]: {sample['stored_path']}")
                    if sample.get("resolved_path"):
                        print(f"      -> {sample['resolved_path']}")
                for sample in missing_matched_path_examples[:5]:
                    print(f"    MATCHED BUT PATH MISSING: {sample['ese_title']} -> {sample['cached_paths']}")
            else:
                print("  WARNING: " + db_report.get("error", "Could not inspect database."))
        except sqlite3.Error as exc:
            db_report = {"available": False, "path": str(db_path), "error": str(exc)}
            print(f"  DATABASE ERROR: {exc}")
    else:
        print("\nYataiDON database: NOT FOUND")
        print("  Checked: " + ", ".join(str(p) for p in db_candidates))
        if args.db:
            print("  The explicit --db path does not exist.")
        else:
            print("  Supply --db with the active scores.db path.")

    all_hashes_matched = len(matched_hashes) == len(unique_hashes) and bool(unique_hashes) and db_report.get("available")
    print("\nInitial assessment")
    if db_report.get("available"):
        if all_hashes_matched:
            print("  PASS: every unique ESE hash exists in YataiDON song_cache.")
        else:
            print("  REVIEW: some ESE hashes do not appear in this song_cache.")
    else:
        print("  INCOMPLETE: cannot verify ESE identifiers without the active YataiDON database.")
    print("  TJA metadata has been sampled; inspect the JSON report for real examples.")

    report_path = args.report or Path(__file__).with_name("tja_playlister_source_audit.json")
    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "read_only": True,
        "paths": {"songs_root": str(songs_root), "ese_root": str(ese_root), "yataidon_root": str(args.yataidon_root), "database": str(db_path) if db_path else None},
        "ese": {
            "song_list_files": len(lists),
            "valid_entries": len(valid_rows),
            "unique_hashes": len(unique_hashes),
            "repeated_hashes_across_lists": len(repeated_across_lists),
            "duplicate_entries_within_list": duplicate_in_list,
            "malformed_rows": invalid_rows[:50],
            "hash_length_counts": dict(sorted(lengths.items())),
            "unusual_hash_examples": [
                {"hash": r["hash"], "title": r["title"], "list": r["list_relative"], "line": r["line"]}
                for r in unusual_hash_rows[:25]
            ],
            "repeated_hash_examples": dict(list(repeated_across_lists.items())[:25]),
            "unmatched_hash_examples": unmatched_examples,
            "matched_hash_missing_path_examples": missing_matched_path_examples,
        },
        "tja": {
            "files_found": len(tja_paths),
            "with_subtitle": subtitle_count,
            "with_genre": sum(genre_counts.values()),
            "with_inline_comments": inline_comment_count,
            "genre_counts": dict(genre_counts.most_common(50)),
            "encoding_counts": dict(encoding_counts),
            "parse_failures": parse_failures[:50],
            "metadata_samples": tja_samples,
        },
        "yataidon_song_cache": db_report,
        "comparison": {
            "matched_unique_ese_hashes": len(matched_hashes),
            "unique_ese_hashes": len(unique_hashes),
            "matched_ese_rows": matched_rows,
            "ese_rows": len(valid_rows),
            "matched_hash_rows_with_missing_path": matched_hash_missing_paths,
            "title_subtitle_mismatches_sample": title_subtitle_mismatches,
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nJSON report saved: {report_path}")
    print("No source files or databases were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
