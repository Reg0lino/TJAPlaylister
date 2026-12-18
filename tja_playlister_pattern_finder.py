#!/usr/bin/env python3
"""Whole-library Pattern Finder aggregation and density calibration.

The per-chart JSON files remain the authoritative source of analysis detail.
This module builds a compact, session-ready cross-library index from their
results; it never merges physical chart copies or rewrites source TJA files.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from tja_playlister_analysis_manifest import update_analysis_manifest

INDEX_SCHEMA_VERSION = 3
DENSITY_CALIBRATION_VERSION = 1
BRANCH_ORDER = ("N", "E", "M")
BRANCH_LABELS = {"N": "NORMAL", "E": "EXPERT", "M": "MASTER"}
SAMPLE_OCCURRENCES_PER_MATCH = 4


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _finite_number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _quantile(values: list[float], fraction: float) -> float:
    """Linear-interpolated quantile with deterministic inclusive endpoints."""
    if not values:
        raise ValueError("A quantile requires at least one value.")
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _scope_rows(course: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    sections = course.get("branch_sections") or []
    continuation: list[str] = []
    for section in sections:
        branch = str(_mapping(section).get("continuation_clock_branch") or "M").upper()
        if branch not in continuation:
            continuation.append(branch)
    common_label = (
        "SHARED + " + " / ".join(continuation) + " CONTINUATION"
        if sections else "FULL COURSE"
    )
    rows: list[tuple[str, Mapping[str, Any]]] = [
        (common_label, _mapping(course.get("common")))
    ]
    for section in sections:
        section_data = _mapping(section)
        section_index = section_data.get("index", "?")
        branches = _mapping(section_data.get("branches"))
        for branch_code in BRANCH_ORDER:
            branch = _mapping(branches.get(branch_code))
            if not branch:
                continue
            rows.append((
                f"SECTION {section_index} · {BRANCH_LABELS[branch_code]}",
                _mapping(branch.get("metrics")),
            ))
    return rows


def _density_samples(results: Iterable[Mapping[str, Any]]) -> list[float]:
    values: list[float] = []
    for result in results:
        analysis = _mapping(result.get("analysis"))
        if result.get("error") or not analysis:
            continue
        for course_value in analysis.get("courses") or []:
            course = _mapping(course_value)
            for _scope, metrics in _scope_rows(course):
                density = _mapping(_mapping(metrics).get("density"))
                value = _finite_number(density.get("average_nps"))
                if value is not None and value > 0:
                    values.append(value)
    return values


def _calibrate_density_values(values: list[float]) -> dict[str, Any]:
    """Build deterministic library-wide NPS tertiles from compact samples."""
    profile: dict[str, Any] = {
        "enabled": False,
        "method": "linear-interpolated library tertiles (33⅓ / 66⅔ percentiles)",
        "sample_count": len(values),
        "distinct_values": len(set(values)),
        "minimum_nps": round(min(values), 4) if values else None,
        "maximum_nps": round(max(values), 4) if values else None,
        "mean_nps": round(statistics.fmean(values), 4) if values else None,
        "median_nps": round(statistics.median(values), 4) if values else None,
        "low_upper_nps": None,
        "medium_upper_nps": None,
        "reason": "",
    }
    if len(values) < 3:
        profile["reason"] = "At least three valid chart-path density samples are needed."
        return profile
    if len(set(values)) < 3:
        profile["reason"] = "The installed charts do not contain enough distinct density values for three useful bands."
        return profile

    low_upper = _quantile(values, 1 / 3)
    medium_upper = _quantile(values, 2 / 3)
    profile["low_upper_nps"] = round(low_upper, 4)
    profile["medium_upper_nps"] = round(medium_upper, 4)
    if not low_upper < medium_upper:
        profile["reason"] = "The density distribution is too concentrated to form distinct Low and Medium boundaries."
        return profile

    profile["enabled"] = True
    profile["reason"] = "Low, Medium and High are balanced from the current library distribution; they are relative labels, not universal difficulty ratings."
    return profile


def calibrate_library_density(results: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Calibrate Low/Medium/High bands to the installed library's NPS tertiles."""
    return _calibrate_density_values(_density_samples(results))


def save_density_calibration(
    analysis_dir: str | Path,
    songs_root: str | Path,
    calibration: Mapping[str, Any],
) -> Path:
    """Atomically store calibration, scoped to the configured Songs root."""
    directory = Path(analysis_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "density_calibration.json"
    root = str(Path(songs_root).expanduser().resolve())
    record = {
        "schema_version": DENSITY_CALIBRATION_VERSION,
        "songs_root": root,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "calibration": dict(calibration),
    }
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n",
            prefix=".density_calibration.", suffix=".tmp",
            dir=directory, delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, destination)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return destination


def load_density_calibration(
    analysis_dir: str | Path,
    songs_root: str | Path,
) -> dict[str, Any] | None:
    """Load enabled calibration only for the matching configured Songs root."""
    path = Path(analysis_dir).expanduser() / "density_calibration.json"
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            return None
        if int(record.get("schema_version", -1)) != DENSITY_CALIBRATION_VERSION:
            return None
        expected_root = str(Path(songs_root).expanduser().resolve()).casefold()
        stored_root = str(record.get("songs_root") or "").casefold()
        if stored_root != expected_root:
            return None
        calibration = record.get("calibration")
        if not isinstance(calibration, dict) or not calibration.get("enabled"):
            return None
        low = _finite_number(calibration.get("low_upper_nps"))
        medium = _finite_number(calibration.get("medium_upper_nps"))
        if low is None or medium is None or low >= medium:
            return None
        return calibration
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
        return None


SPRINT8_TAG_FINDER_VERSION = 1


def _tag_scope_rows(course: Mapping[str, Any]) -> dict[str, list[Mapping[str, Any]]]:
    """Return derived tags keyed by the same common/branch labels as the index."""
    sections = course.get("branch_sections") or []
    continuation: list[str] = []
    for section in sections:
        branch = str(_mapping(section).get("continuation_clock_branch") or "M").upper()
        if branch not in continuation:
            continuation.append(branch)
    common_label = (
        "SHARED + " + " / ".join(continuation) + " CONTINUATION"
        if sections else "FULL COURSE"
    )
    rows: dict[str, list[Mapping[str, Any]]] = {
        common_label: [item for item in course.get("tags", []) if isinstance(item, Mapping)]
    }
    for section in sections:
        section_data = _mapping(section)
        section_index = section_data.get("index", "?")
        branches = _mapping(section_data.get("branches"))
        for branch_code in BRANCH_ORDER:
            branch = _mapping(branches.get(branch_code))
            if not branch:
                continue
            label = f"SECTION {section_index} · {BRANCH_LABELS[branch_code]}"
            rows[label] = [item for item in branch.get("tags", []) if isinstance(item, Mapping)]
    return rows


def build_pattern_finder_index(results: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate triple/quad signatures without merging physical chart copies.

    Each matching chart row represents one physical TJA + course + common/branch
    scope. Only a small set of occurrence locations is included in the UI index;
    the complete occurrence list remains available in the per-chart JSON record.
    """
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    total_files = 0
    density_values: list[float] = []
    successful_files = 0
    cached_files = 0
    error_rows: list[dict[str, str]] = []
    course_count = 0
    path_scope_count = 0
    total_pattern_occurrences = 0
    tag_match_buckets: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    tag_buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for result_value in results:
        result = dict(_mapping(result_value))
        total_files += 1
        relative_path = str(result.get("source_path") or "")
        error = str(result.get("error") or "")
        analysis = _mapping(result.get("analysis"))
        if error or not analysis:
            if error:
                error_rows.append({"source_path": relative_path, "error": error})
            continue
        successful_files += 1
        if result.get("cached"):
            cached_files += 1
        metadata = _mapping(analysis.get("metadata"))
        title = str(metadata.get("title") or Path(relative_path).stem or relative_path)
        artist = str(metadata.get("artist_candidate") or "")
        courses = analysis.get("courses") or []
        for course_position, course_value in enumerate(courses):
            course = _mapping(course_value)
            course_count += 1
            course_index = course.get("course_index", course_position)
            course_name = str(course.get("course") or course.get("course_raw") or "Unknown")
            level = course.get("level")
            tags_by_scope = _tag_scope_rows(course)
            for scope_label, metrics_value in _scope_rows(course):
                metrics = _mapping(metrics_value)
                streams = _mapping(metrics.get("streams"))
                if not metrics:
                    continue
                path_scope_count += 1
                scope_tags = tags_by_scope.get(scope_label, [])
                if scope_tags:
                    tag_match_key = (
                        relative_path.casefold(), str(course_index),
                        course_name.casefold(), scope_label.casefold(),
                    )
                    tag_match = tag_match_buckets.get(tag_match_key)
                    if tag_match is None:
                        match_id = json.dumps(
                            [relative_path, str(course_index), course_name, scope_label],
                            ensure_ascii=False, separators=(",", ":"),
                        )
                        tag_match = {
                            "match_id": match_id,
                            "source_path": relative_path,
                            "title": title,
                            "artist": artist,
                            "course": course_name,
                            "course_index": course_index,
                            "level": level,
                            "scope": scope_label,
                            "tags": {},
                        }
                        tag_match_buckets[tag_match_key] = tag_match
                    for raw_tag in scope_tags:
                        tag = _mapping(raw_tag)
                        group = str(tag.get("group") or "Other")
                        label = str(tag.get("label") or "")
                        if not label:
                            continue
                        tag_key = (group, label)
                        tag_match["tags"].setdefault(tag_key, {
                            "group": group,
                            "label": label,
                            "reason": str(tag.get("reason") or ""),
                            "evidence": dict(_mapping(tag.get("evidence"))),
                        })
                        tag_bucket = tag_buckets.setdefault(tag_key, {
                            "group": group,
                            "label": label,
                            "match_ids": set(),
                            "source_paths": set(),
                        })
                        tag_bucket["match_ids"].add(tag_match_key)
                        tag_bucket["source_paths"].add(relative_path.casefold())
                density_value = _finite_number(_mapping(metrics.get("density")).get("average_nps"))
                note_metrics = _mapping(metrics.get("notes"))
                complexity_value = _finite_number(level)
                don_ratio_value = _finite_number(note_metrics.get("don_ratio"))
                total_hits_value = _finite_number(note_metrics.get("total_hits"))
                if density_value is not None and density_value > 0:
                    density_values.append(density_value)
                for kind, pattern_key, occurrence_key in (
                    ("Triples", "triple_patterns", "triple_occurrences"),
                    ("Quads", "quad_patterns", "quad_occurrences"),
                ):
                    counts = _mapping(streams.get(pattern_key))
                    if not counts:
                        continue
                    occurrences_by_signature: dict[str, list[dict[str, Any]]] = {}
                    for occurrence_value in streams.get(occurrence_key) or []:
                        occurrence = _mapping(occurrence_value)
                        signature = str(occurrence.get("signature") or "")
                        if not signature:
                            continue
                        target = occurrences_by_signature.setdefault(signature, [])
                        if len(target) < SAMPLE_OCCURRENCES_PER_MATCH:
                            start_measure = occurrence.get("start_measure", "?")
                            start_slot = occurrence.get("start_slot", 0)
                            try:
                                start_slot_display = int(start_slot) + 1
                            except (TypeError, ValueError):
                                start_slot_display = start_slot
                            target.append({
                                "start_measure": start_measure,
                                "start_slot": start_slot_display,
                            })
                    for signature, raw_count in counts.items():
                        try:
                            count = max(0, int(raw_count))
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if not signature or count <= 0:
                            continue
                        key = (kind, str(signature))
                        bucket = buckets.setdefault(key, {
                            "kind": kind,
                            "signature": str(signature),
                            "count": 0,
                            "chart_count": 0,
                            "match_count": 0,
                            "charts": {},
                        })
                        bucket["count"] += count
                        total_pattern_occurrences += count
                        match_key = (
                            relative_path.casefold(), str(course_index),
                            course_name.casefold(), scope_label.casefold(),
                        )
                        chart_match = bucket["charts"].get(match_key)
                        if chart_match is None:
                            chart_match = {
                                "source_path": relative_path,
                                "title": title,
                                "artist": artist,
                                "course": course_name,
                                "course_index": course_index,
                                "level": level,
                                "complexity": complexity_value,
                                "don_ratio": don_ratio_value,
                                "average_nps": density_value,
                                "total_hits": int(total_hits_value) if total_hits_value is not None else 0,
                                "scope": scope_label,
                                "count": 0,
                                "sample_occurrences": [],
                            }
                            bucket["charts"][match_key] = chart_match
                        chart_match["count"] += count
                        bucket_occurrences = occurrences_by_signature.get(str(signature), [])
                        have = len(chart_match["sample_occurrences"])
                        remaining = max(0, SAMPLE_OCCURRENCES_PER_MATCH - have)
                        if remaining:
                            chart_match["sample_occurrences"].extend(bucket_occurrences[:remaining])

    patterns: list[dict[str, Any]] = []
    for bucket in buckets.values():
        chart_rows = list(bucket.pop("charts").values())
        chart_rows.sort(key=lambda row: (
            str(row.get("title") or "").casefold(),
            str(row.get("source_path") or "").casefold(),
            str(row.get("course") or "").casefold(),
            str(row.get("course_index", 0)),
            str(row.get("scope") or "").casefold(),
        ))
        bucket["charts"] = chart_rows
        bucket["match_count"] = len(chart_rows)
        bucket["chart_count"] = len({str(row.get("source_path") or "").casefold() for row in chart_rows})
        complexity_values = [
            value for row in chart_rows
            if (value := _finite_number(row.get("complexity"))) is not None
        ]
        don_ratio_values = [
            value for row in chart_rows
            if (value := _finite_number(row.get("don_ratio"))) is not None
        ]
        bucket["average_complexity"] = round(statistics.fmean(complexity_values), 3) if complexity_values else None
        bucket["average_don_ratio"] = round(statistics.fmean(don_ratio_values), 4) if don_ratio_values else None
        patterns.append(bucket)
    patterns.sort(key=lambda row: (
        -int(row["count"]), -int(row["chart_count"]),
        0 if row["kind"] == "Triples" else 1,
        str(row["signature"]),
    ))

    tag_matches: list[dict[str, Any]] = []
    for bucket in tag_match_buckets.values():
        row = dict(bucket)
        row["tags"] = sorted(
            row["tags"].values(), key=lambda tag: (str(tag["group"]).casefold(), str(tag["label"]).casefold())
        )
        tag_matches.append(row)
    tag_matches.sort(key=lambda row: (
        str(row.get("title") or "").casefold(),
        str(row.get("source_path") or "").casefold(),
        str(row.get("course_index", 0)),
        str(row.get("scope") or "").casefold(),
    ))
    tag_catalog = [
        {
            "group": bucket["group"],
            "label": bucket["label"],
            "match_count": len(bucket["match_ids"]),
            "chart_count": len(bucket["source_paths"]),
        }
        for bucket in tag_buckets.values()
    ]
    tag_catalog.sort(key=lambda row: (
        -int(row["chart_count"]), -int(row["match_count"]),
        str(row["group"]).casefold(), str(row["label"]).casefold(),
    ))

    calibration = _calibrate_density_values(density_values)
    return {
        "schema_version": INDEX_SCHEMA_VERSION,
        "summary": {
            "chart_files": total_files,
            "analyzed_files": successful_files,
            "cached_files": cached_files,
            "error_files": len(error_rows),
            "course_count": course_count,
            "path_scope_count": path_scope_count,
            "pattern_count": len(patterns),
            "total_pattern_occurrences": total_pattern_occurrences,
            "tag_count": len(tag_catalog),
            "tag_match_count": len(tag_matches),
        },
        "density_calibration": calibration,
        "errors": error_rows[:200],
        "patterns": patterns,
        "tag_catalog": tag_catalog,
        "tag_matches": tag_matches,
    }


SPRINT6_PATTERN_SCOPE_VERSION = 1


def resolve_pattern_scope_paths(
    catalog_rows: list[Mapping[str, Any]],
    playlist_rows: list[Mapping[str, Any]],
    scope: str,
) -> dict[str, Any]:
    """Resolve a deliberate Pattern Finder scope to physical TJA paths.

    Logical playlist/catalog tracks expand to physical TJA copies. Copies remain
    independent analysis records, while repeated physical paths are de-duplicated.
    """
    labels = {
        "playlist_selected": "Selected playlist tracks",
        "playlist_all": "Current playlist",
        "catalog_selected": "Selected catalog tracks",
        "library": "Entire library",
    }
    if scope not in labels:
        raise ValueError(f"Unknown Pattern Finder scope: {scope!r}")

    by_identity = {
        str(row.get("identity") or ""): row
        for row in catalog_rows
        if str(row.get("identity") or "")
    }
    if scope == "library":
        selected_rows = list(catalog_rows)
    elif scope == "catalog_selected":
        selected_rows = [row for row in catalog_rows if row.get("selected")]
    elif scope == "playlist_all":
        selected_rows = list(playlist_rows)
    else:
        selected_rows = [row for row in playlist_rows if row.get("selected")]

    paths: list[str] = []
    seen: set[str] = set()
    unavailable = 0
    logical_song_count = 0
    for selected in selected_rows:
        row: Mapping[str, Any] | None = selected
        if scope in {"playlist_selected", "playlist_all"}:
            identity = str(selected.get("identity") or "")
            row = by_identity.get(identity) if identity else None
            if row is None:
                unavailable += 1
                continue
        logical_song_count += 1
        raw_paths = row.get("paths") or [row.get("path")]
        for raw_path in raw_paths:
            if not raw_path:
                continue
            candidate = Path(str(raw_path)).expanduser()
            if candidate.suffix.casefold() != ".tja":
                continue
            key = os.path.normcase(os.path.abspath(str(candidate))).casefold()
            if key not in seen:
                seen.add(key)
                paths.append(candidate.as_posix())

    paths.sort(key=str.casefold)
    return {
        "scope": scope,
        "scope_label": labels[scope],
        "logical_song_count": logical_song_count,
        "unavailable_song_count": unavailable,
        "paths": paths,
    }


def analyze_library_patterns(
    paths: Iterable[str | Path],
    songs_root: str | Path,
    analysis_dir: str | Path,
    analysis_iterator: Any,
    progress_callback: Any = None,
    *,
    persist_calibration: bool = True,
    scope_label: str = "Entire library",
    logical_song_count: int | None = None,
) -> dict[str, Any]:
    """Analyze a caller-selected scope and optionally persist library cut-offs.

    Focused scans calculate a temporary density profile for their own results,
    but never overwrite the installed library's calibration file. This keeps
    chart tags stable when a user examines a small selection or one playlist.
    """
    results = analysis_iterator(
        paths,
        songs_root,
        analysis_dir,
        progress_callback=progress_callback,
    )
    index = build_pattern_finder_index(results)
    index["summary"]["scope_label"] = str(scope_label)
    index["summary"]["logical_song_count"] = (
        int(logical_song_count) if logical_song_count is not None else None
    )
    index["density_calibration_persisted"] = bool(persist_calibration)
    if persist_calibration:
        calibration_path = save_density_calibration(
            analysis_dir, songs_root, index["density_calibration"]
        )
        index["density_calibration_file"] = calibration_path.name
    else:
        index["density_calibration_file"] = ""

    # Per-chart JSON records remain the source of truth. The manifest only
    # records the most recent batch summary and current cache coverage.
    try:
        manifest_path = update_analysis_manifest(
            analysis_dir,
            songs_root,
            mode="pattern_finder",
            scope_label=scope_label,
            summary=index.get("summary") or {},
            logical_song_count=logical_song_count,
        )
        index["analysis_manifest_file"] = manifest_path.name
    except OSError as exc:
        index["analysis_manifest_error"] = str(exc)
    return index


__all__ = [
    "INDEX_SCHEMA_VERSION",
    "DENSITY_CALIBRATION_VERSION",
    "SPRINT6_PATTERN_SCOPE_VERSION",
    "build_pattern_finder_index",
    "calibrate_library_density",
    "save_density_calibration",
    "load_density_calibration",
    "resolve_pattern_scope_paths",
    "analyze_library_patterns",
]
