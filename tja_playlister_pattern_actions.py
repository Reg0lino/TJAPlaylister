"""Safe actions for turning Pattern Finder results into playlist entries."""
from __future__ import annotations

import ntpath
import os
from pathlib import Path
from typing import Any, Iterable, Mapping


def _path_key(path: Path) -> str:
    """Return a Windows-friendly, case-insensitive key for an absolute path."""
    return os.path.normcase(os.path.abspath(str(path))).casefold()


def resolve_pattern_playlist_rows(
    source_paths: Iterable[str],
    catalog_rows: Iterable[Mapping[str, Any]],
    songs_root: str | Path,
) -> dict[str, Any]:
    """Resolve Pattern Finder's relative paths to unique logical catalog rows.

    The Pattern Finder index identifies physical TJA files. Playlist storage
    identifies logical YataiDON songs, so duplicate physical copies and repeated
    course/branch matches must collapse to one catalog row before adding.

    Only existing .tja files contained by ``songs_root`` are accepted. The
    caller-supplied paths are deliberately required to be relative; absolute
    paths, traversal, symlink escapes, and non-TJA files are rejected.
    """
    root = Path(songs_root).expanduser().resolve(strict=True)
    catalog_by_path: dict[str, Mapping[str, Any]] = {}

    for row_value in catalog_rows:
        if not isinstance(row_value, Mapping):
            continue
        row = row_value
        raw_paths = row.get("paths")
        if not isinstance(raw_paths, (list, tuple)) or not raw_paths:
            raw_paths = [row.get("path")]
        for raw_path in raw_paths:
            if not raw_path:
                continue
            try:
                candidate = Path(str(raw_path)).expanduser().resolve(strict=True)
                candidate.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                continue
            if candidate.is_file() and candidate.suffix.casefold() == ".tja":
                catalog_by_path[_path_key(candidate)] = row

    songs: list[dict[str, Any]] = []
    seen_physical: set[str] = set()
    seen_logical: set[tuple[str, str, str] | tuple[str, str]] = set()
    missing_paths = 0
    rejected_paths = 0
    duplicate_paths = 0
    duplicate_songs = 0

    for raw_source_path in source_paths:
        if not isinstance(raw_source_path, str) or not raw_source_path.strip():
            rejected_paths += 1
            continue
        raw = raw_source_path.strip()
        # Also recognize Windows absolute paths when tests run on another OS.
        drive, _tail = ntpath.splitdrive(raw)
        relative = Path(raw)
        if relative.is_absolute() or drive or ntpath.isabs(raw):
            rejected_paths += 1
            continue
        try:
            candidate = (root / relative).expanduser().resolve(strict=True)
            candidate.relative_to(root)
        except FileNotFoundError:
            missing_paths += 1
            continue
        except (OSError, RuntimeError):
            missing_paths += 1
            continue
        except ValueError:
            rejected_paths += 1
            continue

        if not candidate.is_file() or candidate.suffix.casefold() != ".tja":
            rejected_paths += 1
            continue

        physical_key = _path_key(candidate)
        if physical_key in seen_physical:
            duplicate_paths += 1
            continue
        seen_physical.add(physical_key)

        row = catalog_by_path.get(physical_key)
        if row is None:
            missing_paths += 1
            continue

        chart_hash = str(row.get("hash") or "")
        title = str(row.get("title") or "")
        subtitle = str(row.get("subtitle") or "")
        # This is the same identity used by playlist serialization. For rows
        # without a hash, keep physical rows separate so the caller can report
        # each as unrepresentable rather than silently collapsing unrelated TJA.
        logical_key: tuple[str, str, str] | tuple[str, str]
        if chart_hash:
            logical_key = (chart_hash, title, subtitle)
        else:
            logical_key = ("__unavailable__", physical_key)
        if logical_key in seen_logical:
            duplicate_songs += 1
            continue
        seen_logical.add(logical_key)
        songs.append(dict(row))

    return {
        "songs": songs,
        "missing_paths": missing_paths,
        "rejected_paths": rejected_paths,
        "duplicate_paths": duplicate_paths,
        "duplicate_songs": duplicate_songs,
    }


def append_pattern_match_songs(
    current_entries: list[dict[str, str]],
    songs: Iterable[Mapping[str, Any]],
) -> dict[str, int]:
    """Append unique, playlistable Pattern Finder songs without reordering.

    ``current_entries`` is mutated by appending new entries. Existing entries
    retain their exact order and contents.
    """
    existing = {
        (
            str(entry.get("hash") or ""),
            str(entry.get("title") or ""),
            str(entry.get("subtitle") or ""),
        )
        for entry in current_entries
    }
    added = 0
    already_present = 0
    not_playlistable = 0

    for song in songs:
        chart_hash = str(song.get("hash") or "")
        if not song.get("playlistable") or not chart_hash:
            not_playlistable += 1
            continue
        entry = {
            "hash": chart_hash,
            "title": str(song.get("title") or ""),
            "subtitle": str(song.get("subtitle") or ""),
        }
        identity = (entry["hash"], entry["title"], entry["subtitle"])
        if identity in existing:
            already_present += 1
            continue
        existing.add(identity)
        current_entries.append(entry)
        added += 1

    return {
        "added": added,
        "already_present": already_present,
        "not_playlistable": not_playlistable,
    }


__all__ = ["resolve_pattern_playlist_rows", "append_pattern_match_songs"]
