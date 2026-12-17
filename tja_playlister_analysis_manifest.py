#!/usr/bin/env python3
"""Small, atomic summary manifest for persistent CHART DNA analysis records."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from tja_playlister_analysis import ANALYZER_VERSION, SCHEMA_VERSION

MANIFEST_VERSION = 1


def update_analysis_manifest(
    analysis_dir: str | Path,
    songs_root: str | Path,
    *,
    mode: str,
    scope_label: str,
    summary: Mapping[str, Any],
    logical_song_count: int | None = None,
) -> Path:
    """Update the analysis inventory and last-run summary atomically.

    Per-chart ``chart_<hash>.json`` records remain authoritative. This file is
    only a lightweight overview of cache coverage and the most recent analysis
    operation; it never replaces or duplicates chart data.
    """
    directory = Path(analysis_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "analysis_manifest.json"
    previous: dict[str, Any] = {}
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                previous = loaded
        except (OSError, UnicodeError, json.JSONDecodeError):
            previous = {}

    completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run = {
        "mode": str(mode),
        "scope_label": str(scope_label),
        "completed_at_utc": completed_at,
        "logical_song_count": int(logical_song_count) if logical_song_count is not None else None,
        "chart_files": int(summary.get("chart_files", 0) or 0),
        "analyzed_files": int(summary.get("analyzed_files", 0) or 0),
        "cached_files": int(summary.get("cached_files", 0) or 0),
        "error_files": int(summary.get("error_files", 0) or 0),
        "course_count": int(summary.get("course_count", 0) or 0),
    }
    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "schema_version": SCHEMA_VERSION,
        "analyzer_version": ANALYZER_VERSION,
        "songs_root": str(Path(songs_root).expanduser().resolve()),
        "updated_at_utc": completed_at,
        "cached_record_count": sum(1 for _ in directory.glob("chart_*.json")),
        "last_run": run,
    }
    if isinstance(previous.get("last_pattern_finder_scan"), dict):
        manifest["last_pattern_finder_scan"] = previous["last_pattern_finder_scan"]
    if isinstance(previous.get("last_single_song_analysis"), dict):
        manifest["last_single_song_analysis"] = previous["last_single_song_analysis"]
    if mode == "pattern_finder":
        manifest["last_pattern_finder_scan"] = run
    elif mode == "single_song_dna":
        manifest["last_single_song_analysis"] = run

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".analysis_manifest.",
            suffix=".tmp",
            dir=directory,
            delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            json.dump(manifest, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, manifest_path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return manifest_path


__all__ = ["MANIFEST_VERSION", "update_analysis_manifest"]
