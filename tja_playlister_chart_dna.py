#!/usr/bin/env python3
"""Application-side orchestration for CHART DNA analysis.

The TJA parser and JSON store remain independent modules. This layer coordinates
per-card requests and returns JSON-ready records for the Qt bridge.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Iterable

from tja_playlister_analysis import analyze_tja_file
from tja_playlister_analysis_store import AnalysisStoreError, TjaAnalysisStore

ProgressCallback = Callable[[int, int, str], None]


def analyze_chart_paths(
    paths: Iterable[str | Path],
    songs_root: str | Path,
    analysis_dir: str | Path,
    progress_callback: ProgressCallback | None = None,
) -> list[dict[str, Any]]:
    """Load current JSON records or analyze/save each physical TJA file.

    Each chart is handled independently: one unavailable or malformed file is
    returned as an error entry without preventing other copies from loading.
    Results contain no absolute source paths, making them safe to pass to QML.
    """
    root = Path(songs_root).expanduser().resolve()
    store = TjaAnalysisStore(analysis_dir, root)

    normalized: list[Path] = []
    seen: set[str] = set()
    for value in paths:
        candidate = Path(value).expanduser()
        key = os.path.normcase(os.path.abspath(str(candidate))).casefold()
        if key not in seen:
            seen.add(key)
            normalized.append(candidate)

    results: list[dict[str, Any]] = []
    total = len(normalized)
    for index, chart_path in enumerate(normalized, start=1):
        relative = str(chart_path)
        try:
            relative = store.relative_path_for(chart_path)
            analysis = store.load_current(chart_path)
            cached = analysis is not None
            if analysis is None:
                analysis = analyze_tja_file(chart_path)
                store.save_analysis(chart_path, analysis)
                # The store saves a portable copy; mirror its source fields in
                # the in-memory result so the QML layer never sees an absolute path.
                source = analysis.get("source")
                if isinstance(source, dict):
                    source.pop("path", None)
                    source["relative_path"] = relative
            results.append({
                "source_path": relative,
                "cached": cached,
                "analysis": analysis,
                "error": "",
            })
        except (OSError, ValueError, AnalysisStoreError, RuntimeError) as exc:
            results.append({
                "source_path": relative,
                "cached": False,
                "analysis": None,
                "error": str(exc),
            })
        except Exception as exc:  # Keep one bad source from killing the card's other copies.
            results.append({
                "source_path": relative,
                "cached": False,
                "analysis": None,
                "error": f"Unexpected analysis error: {exc}",
            })
        if progress_callback is not None:
            progress_callback(index, total, relative)
    return results


__all__ = ["analyze_chart_paths"]
