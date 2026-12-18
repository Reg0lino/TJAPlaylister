#!/usr/bin/env python3
"""Application-side orchestration for CHART DNA analysis.

The TJA parser and JSON store remain independent modules. This layer coordinates
per-card requests, persistence and derived descriptive tags for the UI.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable, Iterable

from tja_playlister_analysis import analyze_tja_file
from tja_playlister_analysis_store import AnalysisStoreError, TjaAnalysisStore
from tja_playlister_chart_dna_tags import TAG_RULES_VERSION, build_dense_passages, classify_chart_metrics
from tja_playlister_pattern_finder import load_density_calibration
from tja_playlister_analysis_manifest import update_analysis_manifest

ProgressCallback = Callable[[int, int, str], None]


def _attach_dense_passages(metrics: dict[str, Any]) -> None:
    """Attach view-only passage details derived from existing measure records."""
    density = metrics.get("density")
    if isinstance(density, dict):
        density["dense_passages"] = build_dense_passages(metrics)


def _add_descriptive_tags(
    analysis: dict[str, Any],
    density_calibration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enrich a view copy with independently versioned course/branch tags."""
    enriched = json.loads(json.dumps(analysis, ensure_ascii=False, allow_nan=False))
    for course in enriched.get("courses", []):
        common_metrics = course.get("common") or {}
        if isinstance(common_metrics, dict):
            _attach_dense_passages(common_metrics)
        course["tags"] = classify_chart_metrics(common_metrics, density_calibration)
        branch_sections = course.get("branch_sections", [])
        if branch_sections:
            course["tags"].append({
                "group": "Mechanics",
                "label": "Branching",
                "reason": f"The course contains {len(branch_sections)} independent branch section(s) with separate Normal, Expert and Master paths.",
                "evidence": {"branch_sections": len(branch_sections)},
                "rules_version": TAG_RULES_VERSION,
            })
        for section in branch_sections:
            for branch in section.get("branches", {}).values():
                branch_metrics = branch.get("metrics") or {}
                if isinstance(branch_metrics, dict):
                    _attach_dense_passages(branch_metrics)
                branch["tags"] = classify_chart_metrics(branch_metrics, density_calibration)
    return enriched


def iter_analyzed_chart_paths(
    paths: Iterable[str | Path],
    songs_root: str | Path,
    analysis_dir: str | Path,
    progress_callback: ProgressCallback | None = None,
):
    """Yield one current analysis at a time to keep whole-library runs bounded.

    The cache/store instance is reused for the full iterator. Every physical
    source is still fingerprinted independently and one bad file does not stop
    later paths from being processed.
    """
    root = Path(songs_root).expanduser().resolve()
    store = TjaAnalysisStore(analysis_dir, root)
    density_calibration = load_density_calibration(analysis_dir, root)

    normalized: list[Path] = []
    seen: set[str] = set()
    for value in paths:
        candidate = Path(value).expanduser()
        key = os.path.normcase(os.path.abspath(str(candidate))).casefold()
        if key not in seen:
            seen.add(key)
            normalized.append(candidate)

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
                source = analysis.get("source")
                if isinstance(source, dict):
                    source.pop("path", None)
                    source["relative_path"] = relative
            result = {
                "source_path": relative,
                "cached": cached,
                "analysis": _add_descriptive_tags(analysis, density_calibration),
                "error": "",
            }
        except (OSError, ValueError, AnalysisStoreError, RuntimeError) as exc:
            result = {
                "source_path": relative,
                "cached": False,
                "analysis": None,
                "error": str(exc),
            }
        except Exception as exc:  # Keep one bad source from killing the card's other copies.
            result = {
                "source_path": relative,
                "cached": False,
                "analysis": None,
                "error": f"Unexpected analysis error: {exc}",
            }
        if progress_callback is not None:
            progress_callback(index, total, relative)
        yield result


def analyze_chart_paths(
    paths: Iterable[str | Path],
    songs_root: str | Path,
    analysis_dir: str | Path,
    progress_callback: ProgressCallback | None = None,
) -> list[dict[str, Any]]:
    """Analyze one card's physical copies and update the lightweight manifest."""
    results = list(iter_analyzed_chart_paths(paths, songs_root, analysis_dir, progress_callback))
    summary = {
        "chart_files": len(results),
        "analyzed_files": sum(1 for item in results if not item.get("error") and item.get("analysis")),
        "cached_files": sum(1 for item in results if item.get("cached")),
        "error_files": sum(1 for item in results if item.get("error")),
        "course_count": sum(len((item.get("analysis") or {}).get("courses") or []) for item in results),
    }
    try:
        update_analysis_manifest(
            analysis_dir,
            songs_root,
            mode="single_song_dna",
            scope_label="Single-song DNA",
            summary=summary,
            logical_song_count=1,
        )
    except OSError:
        # The individual chart JSON records remain valid even if the optional
        # overview manifest cannot be updated (for example, a read-only folder).
        pass
    return results


__all__ = ["analyze_chart_paths", "iter_analyzed_chart_paths"]
