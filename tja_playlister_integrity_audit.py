#!/usr/bin/env python3
"""Read-only integrity audit for TJAPlaylister's full TJA catalog and playlist output."""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from tja_playlister_integrity import (
    analyze_hash_collisions,
    is_valid_combined_hash,
    is_valid_difficulty_hash,
    iter_tja_catalog_paths,
    load_song_cache,
    normalize_text,
    parse_tja_metadata,
    path_key,
    resolve_cached_path,
)

DEFAULT_SONGS_ROOT = Path(r"I:\YataiDON-Windows\Songs")
DEFAULT_ESE_ROOT = DEFAULT_SONGS_ROOT / "ESE-Version-Sorting"
DEFAULT_YATAIDON_ROOT = Path(r"I:\YataiDON-Windows")


def iter_ese_entries(root: Path):
    for list_path in sorted(root.rglob("song_list.txt")):
        try:
            text = list_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = list_path.read_text(encoding="cp932")
        except OSError as exc:
            yield {"error": str(exc), "list": str(list_path)}
            continue
        for line_no, raw in enumerate(text.splitlines(), 1):
            if not raw.strip():
                continue
            fields = raw.rstrip("\r").split("|")
            if len(fields) < 3:
                yield {"invalid": True, "list": list_path.relative_to(root).as_posix(), "line": line_no, "raw": raw[:200]}
                continue
            yield {
                "hash": fields[0].lstrip("\ufeff").strip(),
                "title": fields[1].strip(),
                "subtitle": fields[2].strip(),
                "list": list_path.relative_to(root).as_posix(),
                "line": line_no,
            }


def find_database(explicit: Path | None, root: Path) -> Path | None:
    if explicit:
        return explicit if explicit.is_file() else None
    for name in ("scores.db", "scores_gen3.db"):
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only TJAPlaylister integrity audit")
    parser.add_argument("--songs-root", type=Path, default=DEFAULT_SONGS_ROOT)
    parser.add_argument("--ese-root", type=Path, default=DEFAULT_ESE_ROOT)
    parser.add_argument("--yataidon-root", type=Path, default=DEFAULT_YATAIDON_ROOT)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--report", type=Path, help="Optional compact JSON summary; omitted by default.")
    args = parser.parse_args()

    songs_root = args.songs_root.resolve()
    ese_root = args.ese_root.resolve()
    yataidon_root = args.yataidon_root.resolve()
    if not songs_root.is_dir() or not ese_root.is_dir():
        print("ERROR: Songs root or ESE root does not exist.")
        print(f"Songs: {songs_root}\nESE:   {ese_root}")
        return 2
    db_path = find_database(args.db, yataidon_root)
    if db_path is None:
        print("ERROR: Could not find scores.db. Pass --db with the active database path.")
        return 2

    print("TJAPlaylister integrity audit (READ ONLY)")
    print("=" * 48)
    print(f"Songs root: {songs_root}")
    print(f"ESE root:   {ese_root}")
    print(f"Database:   {db_path}")
    found_databases = [p for p in (yataidon_root / "scores.db", yataidon_root / "scores_gen3.db") if p.is_file()]
    if len(found_databases) > 1 and args.db is None:
        print("NOTE: both score databases exist; using scores.db. Pass --db to select another.")

    # Full recursive scan: ESE is never used as the song catalog boundary.
    tja_paths = iter_tja_catalog_paths(songs_root)
    tja_by_key = {path_key(p): p for p in tja_paths}
    metadata_counts = Counter()
    metadata_samples = {"comment_field": [], "inline_comment": [], "no_subtitle": [], "no_title": []}
    metadata_parse_failures = []
    duplicate_metadata: dict[tuple[str, str], list[str]] = defaultdict(list)
    tja_metadata_by_path = {}
    for path in tja_paths:
        try:
            meta = parse_tja_metadata(path)
            stat = path.stat()
            meta["path"] = str(path)
            meta["size"] = stat.st_size
            meta["mtime_ns"] = stat.st_mtime_ns
            tja_metadata_by_path[path_key(path)] = meta
            metadata_counts[f"encoding:{meta['encoding']}"] += 1
            if meta["subtitle"]:
                metadata_counts["with_subtitle"] += 1
            else:
                metadata_counts["without_subtitle"] += 1
                if len(metadata_samples["no_subtitle"]) < 15:
                    metadata_samples["no_subtitle"].append({"path": str(path), "title": meta["title"]})
            if meta["genre"]:
                metadata_counts["with_genre"] += 1
            if meta["comment_field"]:
                metadata_counts["with_comment_or_artist_field"] += 1
                if len(metadata_samples["comment_field"]) < 15:
                    metadata_samples["comment_field"].append({"path": str(path), "title": meta["title"], "comment_field": meta["comment_field"]})
            if meta["inline_comments"]:
                metadata_counts["with_inline_comments"] += 1
                if len(metadata_samples["inline_comment"]) < 15:
                    metadata_samples["inline_comment"].append({"path": str(path), "title": meta["title"], "inline_comments": meta["inline_comments"][:3]})
            if not meta["title"]:
                metadata_counts["without_title"] += 1
            duplicate_metadata[(normalize_text(meta["title"]), normalize_text(meta["subtitle"]))].append(str(path))
        except Exception as exc:
            metadata_parse_failures.append({"path": str(path), "error": repr(exc)})

    # Read the database without write access.
    records, db_columns = load_song_cache(db_path)
    resolved_by_db_path = {}
    db_path_keys = set()
    hash_groups: dict[str, list[dict]] = defaultdict(list)
    no_hash_records = []
    invalid_hash_records = []
    per_diff_bad = []
    path_resolution_failures = []
    cache_path_duplicates = []
    for record in records:
        resolved = resolve_cached_path(record.get("path", ""), yataidon_root, songs_root)
        record["resolved_path"] = str(resolved) if resolved else None
        if resolved:
            key = path_key(resolved)
            if key in db_path_keys:
                cache_path_duplicates.append(record.get("path", ""))
            db_path_keys.add(key)
            resolved_by_db_path[key] = record
        else:
            path_resolution_failures.append({"stored_path": record.get("path", ""), "title": record.get("title", "")})

        chart_hash = str(record.get("hash") or "")
        if is_valid_combined_hash(chart_hash):
            hash_groups[chart_hash].append(record)
        elif not chart_hash:
            no_hash_records.append({"path": record.get("path", ""), "resolved_path": record.get("resolved_path"), "title": record.get("title", ""), "subtitle": record.get("subtitle", ""), "levels": record.get("levels", "")})
        else:
            invalid_hash_records.append({"path": record.get("path", ""), "hash": chart_hash, "title": record.get("title", "")})
        for index in range(5):
            value = str(record.get(f"hash_{index}") or "")
            if value and not is_valid_difficulty_hash(value):
                per_diff_bad.append({"path": record.get("path", ""), "difficulty_index": index, "hash": value})

    disk_missing_from_cache = [str(path) for key, path in tja_by_key.items() if key not in db_path_keys]
    cache_file_missing = [x for x in path_resolution_failures]
    cache_resolved_non_tja = [
        {"path": x.get("path", ""), "resolved_path": x.get("resolved_path")}
        for x in records if x.get("resolved_path") and Path(x["resolved_path"]).suffix.casefold() != ".tja"
    ]

    # YataiDON's cached mtime is a platform file-clock count, not Python's
    # st_mtime_ns. Do not compare the two. Our application cache uses its own
    # Python size + mtime_ns fingerprints instead.
    cache_size_comparable = 0
    cache_size_mismatches = 0
    for record in records:
        resolved = record.get("resolved_path")
        if not resolved or record.get("size") is None:
            continue
        try:
            cache_size_comparable += 1
            if Path(resolved).stat().st_size != int(record["size"]):
                cache_size_mismatches += 1
        except OSError:
            pass
    collision_report = analyze_hash_collisions(records)

    # ESE is an optional source of version/category memberships. Hashes not in
    # the installed cache are reported, never forced into the catalog.
    ese_rows = list(iter_ese_entries(ese_root))
    valid_ese_rows = [r for r in ese_rows if "hash" in r]
    invalid_ese_rows = [r for r in ese_rows if r.get("invalid") or r.get("error")]
    ese_hashes = {r["hash"] for r in valid_ese_rows if is_valid_combined_hash(r["hash"])}
    ese_invalid_ids = [r for r in valid_ese_rows if not is_valid_combined_hash(r["hash"])]
    cache_hashes = set(hash_groups)
    matched_ese_hashes = ese_hashes & cache_hashes
    unmatched_ese = [r for r in valid_ese_rows if is_valid_combined_hash(r["hash"]) and r["hash"] not in cache_hashes]
    cache_by_exact_meta: dict[tuple[str, str], list[dict]] = defaultdict(list)
    cache_by_title: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        cache_by_exact_meta[(normalize_text(record.get("title", "")), normalize_text(record.get("subtitle", "")))].append(record)
        cache_by_title[normalize_text(record.get("title", ""))].append(record)
    unmatched_exact_meta_candidates = 0
    unmatched_title_candidates = 0
    unmatched_meta_examples = []
    for row in unmatched_ese:
        exact = cache_by_exact_meta.get((normalize_text(row["title"]), normalize_text(row["subtitle"])), [])
        title_only = cache_by_title.get(normalize_text(row["title"]), [])
        if exact:
            unmatched_exact_meta_candidates += 1
            if len(unmatched_meta_examples) < 30:
                unmatched_meta_examples.append({"ese": row, "candidate_count": len(exact), "candidates": [{"path": c.get("path"), "hash": c.get("hash"), "title": c.get("title"), "subtitle": c.get("subtitle")} for c in exact[:5]]})
        elif title_only:
            unmatched_title_candidates += 1

    duplicate_meta_groups = [
        {"title": key[0], "subtitle": key[1], "path_count": len(paths), "paths": paths[:10]}
        for key, paths in duplicate_metadata.items() if len(paths) > 1
    ]
    duplicate_meta_groups.sort(key=lambda x: -x["path_count"])

    print("\nFull installed TJA library")
    print(f"  TJA files found:                {len(tja_paths):,}")
    print(f"  TJA parse failures:             {len(metadata_parse_failures):,}")
    print(f"  Exact path matches in cache:    {len(db_path_keys):,} / {len(tja_paths):,}")
    print(f"  Disk TJA files absent from DB:  {len(disk_missing_from_cache):,}")
    print(f"  Cache paths that do not resolve:{len(cache_file_missing):,}")
    print(f"  Cache rows without a hash:      {len(no_hash_records):,}")
    print(f"  Cache rows with invalid hash:   {len(invalid_hash_records):,}")
    print(f"  Cache size matches:             {cache_size_comparable - cache_size_mismatches:,} / {cache_size_comparable:,}")
    print("  Cache mtime comparison:         skipped (YataiDON file-clock units are platform-specific)")
    print(f"  Hash collision groups:          {collision_report['collision_groups']:,}")
    print(f"  Ambiguous collision groups:     {collision_report['ambiguous_groups']:,}")

    print("\nMetadata coverage")
    for key in sorted(metadata_counts):
        print(f"  {key:34} {metadata_counts[key]:,}")
    print(f"  Distinct normalized title/artist pairs: {len(duplicate_metadata):,}")
    print(f"  Repeated title/artist pairs:             {len(duplicate_meta_groups):,}")

    print("\nESE reference coverage (not the catalog boundary)")
    print(f"  ESE entries:                    {len(valid_ese_rows):,}")
    print(f"  Unique valid ESE hashes:        {len(ese_hashes):,}")
    print(f"  Exact hash matches:             {len(matched_ese_hashes):,} / {len(ese_hashes):,}")
    print(f"  ESE sentinel/invalid hashes:    {len(ese_invalid_ids):,}")
    print(f"  Unmatched ESE rows w/ exact metadata candidate: {unmatched_exact_meta_candidates:,}")
    print(f"  Unmatched ESE rows w/ title-only candidate:      {unmatched_title_candidates:,}")

    if args.report:
        report = {
            "read_only": True,
            "paths": {"songs_root": str(songs_root), "ese_root": str(ese_root), "database": str(db_path)},
            "full_library": {
                "tja_files": len(tja_paths),
                "cache_rows": len(records),
                "exact_path_matches": len(db_path_keys),
                "disk_tja_absent_from_cache": len(disk_missing_from_cache),
                "cache_paths_unresolved": len(cache_file_missing),
                "hashless_rows": len(no_hash_records),
                "invalid_hash_rows": len(invalid_hash_records),
                "cache_size_comparable": cache_size_comparable,
                "cache_size_mismatches": cache_size_mismatches,
                "hash_collision_groups": collision_report["collision_groups"],
                "ambiguous_collision_groups": collision_report["ambiguous_groups"],
                "ambiguous_collision_examples": [
                    {"hash": item["hash"], "records": item["records"]}
                    for item in collision_report["examples"] if not item["safe_by_exact_title_subtitle"]
                ][:5],
            },
            "tja_metadata": {
                "counts": dict(metadata_counts),
                "parse_failures": len(metadata_parse_failures),
                "repeated_title_subtitle_pairs": len(duplicate_meta_groups),
            },
            "ese_reference": {
                "list_files": len(list(ese_root.rglob("song_list.txt"))),
                "valid_rows": len(valid_ese_rows),
                "unique_valid_hashes": len(ese_hashes),
                "exact_hash_matches": len(matched_ese_hashes),
                "unmatched_unique_hashes": len(ese_hashes - cache_hashes),
                "invalid_hash_rows": len(ese_invalid_ids),
                "malformed_rows": len(invalid_ese_rows),
            },
            "notes": [
                "ESE is enrichment only; the catalog scans all TJA files outside auxiliary folders.",
                "YataiDON mtime is not compared with Python st_mtime_ns.",
                "TJAPlaylister output belongs under Songs/TJAPlaylister.",
            ],
        }
        output = args.report
        if not output.is_absolute():
            output = Path.cwd() / output
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nCompact report saved: {output}")
    print("No TJA files or YataiDON databases were modified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
