#!/usr/bin/env python3
"""Read-only TJA chart analysis for TJAPlaylister.

This module deliberately has no Qt dependency.  It parses physical .tja files
into course-level chart metrics, branch-specific metrics, pattern signatures,
and note-occurrence locations.  Persistence and UI integration are handled by
separate layers in later development steps.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = 3
ANALYZER_VERSION = 3
__all__ = ["SCHEMA_VERSION", "ANALYZER_VERSION", "AnalysisError", "analyze_tja_file", "analyze_tja_text"]

HIT_TYPES = {
    "1": "D",
    "2": "K",
    "3": "BD",
    "4": "BK",
}
ROLL_TYPES = {"5": "roll", "6": "big_roll"}
BALLOON_TYPES = {"7": "balloon", "9": "kusudama"}
COURSE_CODES = {"0": "Easy", "1": "Normal", "2": "Hard", "3": "Oni", "4": "Ura"}
BRANCH_ORDER = ("N", "E", "M")


@dataclass(frozen=True)
class _SourceLine:
    number: int
    text: str


class AnalysisError(RuntimeError):
    """Raised when a TJA source cannot be read or decoded."""


def _decode_tja(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    for encoding in ("utf-8", "cp932", "shift_jis"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    try:
        return raw.decode("cp932", errors="replace"), "cp932-replace"
    except LookupError as exc:  # pragma: no cover - CPython always ships cp932
        raise AnalysisError(f"Could not decode TJA source: {exc}") from exc


def analyze_tja_file(path: str | Path) -> dict[str, Any]:
    """Analyze one physical TJA file without modifying it."""
    source = Path(path).expanduser()
    if not source.is_file():
        raise AnalysisError(f"TJA file not found: {source}")
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise AnalysisError(f"Could not read TJA file {source}: {exc}") from exc
    text, encoding = _decode_tja(raw)
    return analyze_tja_text(
        text,
        source_path=str(source.resolve()),
        encoding=encoding,
        source_sha256=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw),
    )


def analyze_tja_text(
    text: str,
    *,
    source_path: str | Path = "<memory>",
    encoding: str = "memory",
    source_sha256: str | None = None,
    size_bytes: int | None = None,
) -> dict[str, Any]:
    """Analyze TJA text; useful for tests and callers that already read a file."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    raw_size = len(text.encode("utf-8")) if size_bytes is None else int(size_bytes)
    digest = source_sha256 or hashlib.sha256(text.encode("utf-8")).hexdigest()
    header, inline_comments, chart_blocks, file_warnings = _extract_chart_blocks(text)

    title = _first_value(header, "TITLEEN", "TITLE", "TITLEJA") or Path(str(source_path)).stem
    title_ja = _first_value(header, "TITLEJA")
    subtitle_raw = _first_value(header, "SUBTITLEEN", "SUBTITLE", "SUBTITLEJA")
    subtitle = subtitle_raw
    if subtitle.startswith(("++", "--")):
        subtitle = subtitle[2:]
    elif subtitle.startswith("/ "):
        subtitle = subtitle[2:]
    artist_field = _first_value(header, "ARTISTEN", "ARTIST")
    comment_field = _first_value(header, "COMMENTEN", "COMMENT")
    artist = artist_field or comment_field or subtitle
    metadata = {
        "title": title,
        "title_ja": title_ja,
        "subtitle": subtitle,
        "subtitle_raw": subtitle_raw,
        "artist_candidate": artist,
        "artist_field": artist_field,
        "comment_field": comment_field,
        "genre": _first_value(header, "GENRE"),
        "wave": _first_value(header, "WAVE"),
        "offset": _parse_float(_first_value(header, "OFFSET")),
        "demostart": _parse_float(_first_value(header, "DEMOSTART")),
        "comments": list(dict.fromkeys(inline_comments)),
        "base_bpm": _parse_float(_first_value(header, "BPM")),
    }

    courses: list[dict[str, Any]] = []
    for course_index, block in enumerate(chart_blocks):
        start_bpm = _parse_float(_first_value(block["fields"], "BPM"))
        if start_bpm is None:
            start_bpm = metadata["base_bpm"]
        course_warnings = list(block["warnings"])
        if start_bpm is None:
            course_warnings.append("No starting BPM is declared; time-based metrics remain unavailable until a valid #BPMCHANGE.")
        ast, ast_warnings = _build_branch_ast(block["body"])
        course_warnings.extend(ast_warnings)
        clock = _Clock(bpm=start_bpm)
        common = _MetricsBucket("common", block["fields"], base_bpm=start_bpm)
        branch_sections: list[dict[str, Any]] = []
        _analyze_elements(ast, clock, common, branch_sections, course_warnings, block["fields"])
        common.flush_run()
        common.finish_open_specials(clock, course_warnings)
        course_result = {
            "course": block["course"],
            "course_raw": block["course_raw"],
            "course_index": course_index,
            "level": block["level"],
            "player": block["player"],
            "balloon_targets": _parse_int_list(block["fields"].get("BALLOON", "")),
            "has_branches": bool(branch_sections),
            "common": common.to_dict(clock),
            "branch_sections": branch_sections,
            "warnings": list(dict.fromkeys(course_warnings)),
        }
        courses.append(course_result)

    return {
        "schema_version": SCHEMA_VERSION,
        "analyzer_version": ANALYZER_VERSION,
        "source": {
            "path": str(source_path),
            "sha256": digest,
            "size_bytes": raw_size,
            "encoding": encoding,
        },
        "metadata": metadata,
        "courses": courses,
        "warnings": list(dict.fromkeys(file_warnings)),
    }


def _split_comment(line: str) -> tuple[str, str]:
    code, marker, comment = line.partition("//")
    return code.strip(), comment.strip() if marker else ""


def _extract_chart_blocks(text: str) -> tuple[dict[str, str], list[str], list[dict[str, Any]], list[str]]:
    global_fields: dict[str, str] = {}
    inline_comments: list[str] = []
    chart_blocks: list[dict[str, Any]] = []
    warnings: list[str] = []
    current_course: dict[str, str] | None = None
    active_chart: dict[str, Any] | None = None

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line, comment = _split_comment(raw_line)
        if comment:
            inline_comments.append(comment)
        if not line:
            continue
        upper = line.upper()

        if active_chart is not None:
            if upper.startswith("#END"):
                active_chart["ended"] = True
                active_chart["end_line"] = line_number
                chart_blocks.append(active_chart)
                active_chart = None
            elif upper.startswith("#START"):
                active_chart["warnings"].append(f"Line {line_number}: #START encountered before the previous #END.")
                active_chart["body"].append(_SourceLine(line_number, line))
            else:
                active_chart["body"].append(_SourceLine(line_number, line))
            continue

        if upper.startswith("#END"):
            warnings.append(f"Line {line_number}: #END has no matching #START.")
            continue
        if upper.startswith("#START"):
            if current_course is None:
                current_course = {"COURSE": "Unknown"}
            player_match = re.search(r"\bP([12])\b", upper)
            fields = dict(current_course)
            active_chart = {
                "course_raw": fields.get("COURSE", "Unknown"),
                "course": _normalize_course(fields.get("COURSE", "Unknown")),
                "level": _parse_level(fields.get("LEVEL", "")),
                "player": f"P{player_match.group(1)}" if player_match else "",
                "fields": fields,
                "body": [],
                "warnings": [],
                "start_line": line_number,
                "ended": False,
            }
            continue

        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().upper()
        value = value.strip()
        if key == "COURSE":
            current_course = {"COURSE": value}
        elif key in {"LEVEL", "BALLOON", "BALLOONNOR", "BALLOONEXP", "BALLOONMAS", "SCOREINIT", "SCOREDIFF", "EXAM1", "EXAM2", "EXAM3"}:
            if current_course is None:
                current_course = {"COURSE": "Unknown"}
            current_course[key] = value
        else:
            global_fields[key] = value
            if current_course is not None and key == "BPM":
                # Some legacy files repeat BPM between COURSE and #START.
                current_course[key] = value

    if active_chart is not None:
        active_chart["warnings"].append("Chart has #START but no matching #END.")
        chart_blocks.append(active_chart)
    if not chart_blocks:
        warnings.append("No complete #START/#END chart blocks were found.")
    return global_fields, inline_comments, chart_blocks, warnings


def _first_value(fields: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = fields.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _normalize_course(value: str) -> str:
    raw = str(value or "Unknown").strip()
    if raw.casefold() == "edit":
        return "Ura"  # TJA's Edit course is conventionally the Ura Oni chart.
    return COURSE_CODES.get(raw, raw[:1].upper() + raw[1:].lower() if raw else "Unknown")


def _parse_float(value: Any) -> float | None:
    try:
        result = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _parse_level(value: str) -> int | None:
    match = re.search(r"-?\d+", str(value or ""))
    return int(match.group(0)) if match else None


def _parse_int_list(value: str) -> list[int]:
    result: list[int] = []
    for part in re.split(r"[,，]", str(value or "")):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError:
            continue
    return result


def _build_branch_ast(lines: Iterable[_SourceLine]) -> tuple[list[Any], list[str]]:
    elements: list[Any] = []
    warnings: list[str] = []
    active_section: dict[str, Any] | None = None
    active_path: str | None = None

    def target() -> list[_SourceLine]:
        if active_section is not None and active_path is not None:
            return active_section["branches"].setdefault(active_path, [])
        return elements

    for source_line in lines:
        line = source_line.text
        upper = line.strip().upper()
        if upper.startswith("#BRANCHSTART"):
            if active_section is not None:
                warnings.append(
                    f"Line {source_line.number}: nested #BRANCHSTART is not supported; "
                    "the nested command is retained as an ordinary chart command."
                )
                target().append(source_line)
                continue
            raw = line.split(None, 1)[1] if len(line.split(None, 1)) == 2 else ""
            parts = [part.strip() for part in raw.split(",")]
            active_section = {
                "condition": parts[0] if parts else "",
                "thresholds": [_parse_float(part) for part in parts[1:3]],
                "raw_condition": raw,
                "branches": {},
            }
            active_path = None
        elif upper in {"#N", "#E", "#M"}:
            if active_section is None:
                warnings.append(f"Line {source_line.number}: {line} branch path marker appears outside a #BRANCHSTART block.")
                target().append(source_line)
            else:
                active_path = upper[1:]
                active_section["branches"].setdefault(active_path, [])
        elif upper.startswith("#BRANCHEND"):
            if active_section is None:
                warnings.append("#BRANCHEND has no matching #BRANCHSTART.")
            else:
                elements.append({"branch_section": active_section})
                active_section = None
                active_path = None
        else:
            target().append(source_line)

    if active_section is not None:
        warnings.append("Branch section has #BRANCHSTART but no matching #BRANCHEND.")
        elements.append({"branch_section": active_section})
    return elements, warnings


@dataclass
class _Clock:
    bpm: float | None = None
    seconds: float = 0.0
    beat: float = 0.0
    measure_index: int = 0
    measure_beats: float = 4.0
    meter_numerator: float = 4.0
    meter_denominator: float = 4.0
    scroll: float = 1.0
    gogo: bool = False
    next_measure_beats: float | None = None
    next_meter_numerator: float | None = None
    next_meter_denominator: float | None = None


@dataclass
class _Control:
    index: int
    command: str
    argument: str
    line_number: int


class _MetricsBucket:
    def __init__(self, label: str, course_fields: dict[str, str], *, base_bpm: float | None = None):
        self.label = label
        self.course_fields = course_fields
        self.base_bpm = base_bpm
        self.notes = Counter()
        self.rolls = Counter()
        self.roll_details: list[dict[str, Any]] = []
        self.pattern_counts: dict[str, Counter] = {"triples": Counter(), "quads": Counter()}
        self.rhythm_counts: dict[str, Counter] = {"triples": Counter(), "quads": Counter()}
        self.occurrences: dict[str, list[dict[str, Any]]] = {"triples": [], "quads": []}
        self.long_runs: list[dict[str, Any]] = []
        self.run_histogram = Counter()
        self.current_run: list[dict[str, Any]] = []
        self.measure_records: list[dict[str, Any]] = []
        self.meter_bars: Counter = Counter()
        self.bpm_events: list[dict[str, Any]] = []
        self.scroll_events: list[dict[str, Any]] = []
        self.delay_events: list[dict[str, Any]] = []
        self.bpm_change_count = 0
        self.scroll_change_count = 0
        self.delay_seconds = 0.0
        self.gogo_blocks = 0
        self.section_count = 0
        self.open_special: dict[str, Any] | None = None
        self.branch = label if label in BRANCH_ORDER else None
        self.balloon_targets = self._balloon_targets_for(self.branch)
        self.roll_duration_seconds = 0.0
        self.total_beats = 0.0
        self.total_measure_seconds = 0.0
        self.pending_elapsed_seconds = 0.0
        self.gogo_measures = 0
        self._balloon_index = 0

    def _balloon_targets_for(self, branch: str | None = None) -> list[int]:
        if branch:
            suffix = {"N": "NOR", "E": "EXP", "M": "MAS"}.get(branch, "")
            key = f"BALLOON{suffix}" if suffix else ""
            specific = _parse_int_list(self.course_fields.get(key, "")) if key else []
            if specific:
                return specific
        return _parse_int_list(self.course_fields.get("BALLOON", ""))

    def add_hit(self, note: str, event: dict[str, Any]) -> None:
        token = HIT_TYPES[note]
        self.notes[token] += 1
        self.current_run.append({**event, "type": token})

    def add_special_start(self, note: str, event: dict[str, Any], warnings: list[str]) -> None:
        self.flush_run()
        kind = ROLL_TYPES.get(note) or BALLOON_TYPES.get(note)
        if self.open_special is not None:
            warnings.append(f"Measure {event['measure']}: special note starts before the previous roll/balloon ended.")
        if note in ROLL_TYPES:
            self.rolls[kind] += 1
        elif note == "7":
            self.rolls["balloon"] += 1
        elif note == "9":
            self.rolls["kusudama"] += 1
        target = None
        if note in BALLOON_TYPES:
            target = self.balloon_targets[self._balloon_index] if self._balloon_index < len(self.balloon_targets) else None
            if target is None:
                warnings.append(f"Measure {event['measure']}: {kind} has no matching BALLOON target value.")
            elif target <= 0:
                warnings.append(f"Measure {event['measure']}: {kind} has an invalid BALLOON target value ({target}).")
            self._balloon_index += 1
        self.open_special = {"kind": kind, "start": dict(event), "target_hits": target}

    def close_special(self, event: dict[str, Any], warnings: list[str]) -> None:
        self.flush_run()
        if self.open_special is None:
            warnings.append(f"Measure {event['measure']}: roll/balloon end (8) has no matching start.")
            return
        start = self.open_special["start"]
        duration = max(0.0, float(event["seconds"] - start["seconds"]))
        self.roll_duration_seconds += duration
        self.roll_details.append({
            "kind": self.open_special["kind"],
            "start_measure": start["measure"],
            "start_slot": start["slot"],
            "end_measure": event["measure"],
            "end_slot": event["slot"],
            "start_beat": _round(start["beat"]),
            "end_beat": _round(event["beat"]),
            "start_seconds": _round(start["seconds"]),
            "end_seconds": _round(event["seconds"]),
            "duration_seconds": _round(duration),
            "target_hits": self.open_special["target_hits"],
        })
        self.open_special = None

    def flush_run(self) -> None:
        if not self.current_run:
            return
        run = self.current_run
        length = len(run)
        self.run_histogram[str(length)] += 1
        if length >= 5:
            self.long_runs.append(_run_location(run))
        for size, name in ((3, "triples"), (4, "quads")):
            for start_index in range(max(0, length - size + 1)):
                window = run[start_index:start_index + size]
                note_types = [event["type"] for event in window]
                signature = _rhythm_signature(note_types)
                big_note_positions = [
                    index for index, note_type in enumerate(note_types)
                    if note_type in {"BD", "BK"}
                ]
                beat_intervals = [
                    _round(window[i + 1]["beat"] - window[i]["beat"])
                    for i in range(size - 1)
                ]
                second_intervals = [
                    _round(window[i + 1]["seconds"] - window[i]["seconds"])
                    for i in range(size - 1)
                ]
                rhythm_key = ",".join(_format_number(value) for value in beat_intervals)
                self.pattern_counts[name][signature] += 1
                self.rhythm_counts[name][f"{signature}|{rhythm_key}"] += 1
                self.occurrences[name].append({
                    "signature": signature,
                    "note_types": note_types,
                    "big_note_positions": big_note_positions,
                    "big_note_count": len(big_note_positions),
                    "start_measure": window[0]["measure"],
                    "start_slot": window[0]["slot"],
                    "end_measure": window[-1]["measure"],
                    "end_slot": window[-1]["slot"],
                    "start_beat": _round(window[0]["beat"]),
                    "end_beat": _round(window[-1]["beat"]),
                    "start_seconds": _round(window[0]["seconds"]),
                    "end_seconds": _round(window[-1]["seconds"]),
                    "intervals_beats": beat_intervals,
                    "intervals_seconds": second_intervals,
                    "context_before": [_rhythm_token(event["type"]) for event in run[max(0, start_index - 2):start_index]],
                    "context_after": [_rhythm_token(event["type"]) for event in run[start_index + size:start_index + size + 2]],
                    "context_before_note_types": [event["type"] for event in run[max(0, start_index - 2):start_index]],
                    "context_after_note_types": [event["type"] for event in run[start_index + size:start_index + size + 2]],
                    "bpms": [event["bpm"] for event in window],
                    "scrolls": [event["scroll"] for event in window],
                    "gogo": all(bool(event["gogo"]) for event in window),
                    "contains_gogo": any(bool(event["gogo"]) for event in window),
                    "scroll": window[0]["scroll"],
                })
        self.current_run = []

    def finalize_pending_elapsed(self) -> None:
        if self.pending_elapsed_seconds:
            self.total_measure_seconds += self.pending_elapsed_seconds
            self.pending_elapsed_seconds = 0.0

    def finish_open_specials(
        self,
        clock: _Clock,
        warnings: list[str],
        *,
        check_gogo: bool = True,
    ) -> None:
        self.flush_run()
        self.finalize_pending_elapsed()
        if self.open_special is not None:
            start = self.open_special["start"]
            warnings.append(f"Measure {start['measure']}: {self.open_special['kind']} starts but has no closing 8.")
            self.open_special = None
        if check_gogo and clock.gogo:
            warnings.append("Go-Go section is still active at the end of this chart segment.")

    def add_measure(
        self, measure_index: int, hits: int, beats: float, seconds: float, gogo: bool,
        meter_numerator: float, meter_denominator: float,
    ) -> None:
        nps = hits / seconds if seconds > 0 else None
        meter_label = f"{_format_number(meter_numerator)}/{_format_number(meter_denominator)}"
        self.meter_bars[meter_label] += 1
        self.measure_records.append({
            "measure": measure_index,
            "hits": hits,
            "beats": _round(beats),
            "duration_seconds": _round(seconds),
            "nps": _round(nps) if nps is not None else None,
            "gogo": bool(gogo),
        })
        self.total_beats += beats
        self.total_measure_seconds += seconds
        if gogo:
            self.gogo_measures += 1

    def to_dict(self, clock: _Clock) -> dict[str, Any]:
        small_don = self.notes["D"]
        small_ka = self.notes["K"]
        big_don = self.notes["BD"]
        big_ka = self.notes["BK"]
        don_total = small_don + big_don
        ka_total = small_ka + big_ka
        total_hits = don_total + ka_total
        measure_nps = [row["nps"] for row in self.measure_records if row["nps"] is not None]
        measure_hits = [row["hits"] for row in self.measure_records]
        triple_total = sum(self.pattern_counts["triples"].values())
        quad_total = sum(self.pattern_counts["quads"].values())
        average_nps = total_hits / self.total_measure_seconds if self.total_measure_seconds > 0 else None
        total_meter_bars = sum(self.meter_bars.values())
        meter_rows: list[dict[str, Any]] = []
        three_four_bars = 0
        odd_meter_bars = 0
        for signature, count in sorted(self.meter_bars.items()):
            raw_num, raw_den = signature.split("/", 1)
            family, normalized = _meter_family(raw_num, raw_den)
            percentage = _round(count * 100.0 / total_meter_bars) if total_meter_bars else 0.0
            meter_rows.append({
                "signature": signature, "normalized_signature": normalized,
                "family": family, "bars": int(count), "percentage": percentage,
            })
            if family == "three_four":
                three_four_bars += count
            elif family == "odd":
                odd_meter_bars += count
        three_four_signatures = [row for row in meter_rows if row["family"] == "three_four"]
        odd_meter_signatures = [row for row in meter_rows if row["family"] == "odd"]
        return {
            "notes": {
                "total_hits": total_hits,
                "small_don": small_don,
                "small_ka": small_ka,
                "big_don": big_don,
                "big_ka": big_ka,
                "don_total": don_total,
                "ka_total": ka_total,
                "don_ratio": _round(don_total / total_hits) if total_hits else 0.0,
                "ka_ratio": _round(ka_total / total_hits) if total_hits else 0.0,
                "small_ratio": _round((small_don + small_ka) / total_hits) if total_hits else 0.0,
                "big_ratio": _round((big_don + big_ka) / total_hits) if total_hits else 0.0,
            },
            "meter": {
                "total_bars": total_meter_bars,
                "signatures": meter_rows,
                "three_four_bars": int(three_four_bars),
                "three_four_percentage": _round(three_four_bars * 100.0 / total_meter_bars) if total_meter_bars else 0.0,
                "three_four_signatures": three_four_signatures,
                "odd_meter_bars": int(odd_meter_bars),
                "odd_meter_percentage": _round(odd_meter_bars * 100.0 / total_meter_bars) if total_meter_bars else 0.0,
                "odd_meter_signatures": odd_meter_signatures,
            },
            "special_notes": {
                "rolls": self.rolls["roll"],
                "big_rolls": self.rolls["big_roll"],
                "balloons": self.rolls["balloon"],
                "kusudama": self.rolls["kusudama"],
                "total_roll_and_balloon_duration_seconds": _round(self.roll_duration_seconds),
                "details": self.roll_details,
            },
            "timing": {
                "base_bpm": _round(self.base_bpm) if self.base_bpm is not None else None,
                "final_bpm": _round(clock.bpm) if clock.bpm is not None else None,
                "bpm_changes": self.bpm_change_count,
                "scroll_changes": self.scroll_change_count,
                "delay_events": len(self.delay_events),
                "total_delay_seconds": _round(self.delay_seconds),
                "elapsed_seconds": _round(self.total_measure_seconds),
                "chart_beats": _round(self.total_beats),
                "measure_count": len(self.measure_records),
                "gogo_blocks": self.gogo_blocks,
                "gogo_measures": self.gogo_measures,
                "sections": self.section_count,
                "bpm_events": self.bpm_events,
                "scroll_events": self.scroll_events,
                "delays": self.delay_events,
            },
            "density": {
                "average_nps": _round(average_nps) if average_nps is not None else None,
                "average_measure_nps": _round(sum(measure_nps) / len(measure_nps)) if measure_nps else None,
                "maximum_measure_nps": _round(max(measure_nps)) if measure_nps else None,
                "average_measure_hits": _round(sum(measure_hits) / len(measure_hits)) if measure_hits else 0.0,
                "maximum_measure_hits": max(measure_hits) if measure_hits else 0,
                "measures": self.measure_records,
            },
            "streams": {
                "run_count": sum(self.run_histogram.values()),
                "run_length_histogram": dict(sorted(self.run_histogram.items(), key=lambda item: int(item[0]))),
                "longest_run": max((int(key) for key in self.run_histogram), default=0),
                "long_stream_count": sum(count for key, count in self.run_histogram.items() if int(key) >= 5),
                "triples": triple_total,
                "quads": quad_total,
                "triple_rate_per_100_hits": _round(triple_total * 100 / total_hits) if total_hits else 0.0,
                "quad_rate_per_100_hits": _round(quad_total * 100 / total_hits) if total_hits else 0.0,
                "triple_patterns": _counter_dict(self.pattern_counts["triples"]),
                "quad_patterns": _counter_dict(self.pattern_counts["quads"]),
                "triple_rhythm_signatures": _counter_dict(self.rhythm_counts["triples"]),
                "quad_rhythm_signatures": _counter_dict(self.rhythm_counts["quads"]),
                "long_runs": self.long_runs,
                "triple_occurrences": self.occurrences["triples"],
                "quad_occurrences": self.occurrences["quads"],
            },
            "totals": {
                "roll_and_balloon_markers": sum(self.rolls.values()),
                "total_chart_events": total_hits + sum(self.rolls.values()),
            },
        }


def _analyze_elements(
    elements: list[Any],
    clock: _Clock,
    common: _MetricsBucket,
    branch_sections: list[dict[str, Any]],
    warnings: list[str],
    course_fields: dict[str, str],
) -> None:
    pending_lines: list[_SourceLine] = []
    for element in elements:
        if isinstance(element, _SourceLine):
            pending_lines.append(element)
            continue
        _analyze_lines(pending_lines, clock, common, warnings)
        pending_lines.clear()
        common.flush_run()

        section = element["branch_section"]
        entry_clock = deepcopy(clock)
        branch_results: dict[str, Any] = {}
        branch_clocks: dict[str, _Clock] = {}
        for branch in BRANCH_ORDER:
            if branch not in section["branches"]:
                continue
            branch_clock = deepcopy(entry_clock)
            branch_bucket = _MetricsBucket(branch, course_fields, base_bpm=branch_clock.bpm)
            branch_lines = section["branches"][branch]
            branch_warnings: list[str] = []
            _analyze_lines(branch_lines, branch_clock, branch_bucket, branch_warnings)
            branch_bucket.finish_open_specials(branch_clock, branch_warnings, check_gogo=False)
            branch_results[branch] = {
                "metrics": branch_bucket.to_dict(branch_clock),
                "warnings": list(dict.fromkeys(branch_warnings)),
            }
            branch_clocks[branch] = branch_clock
        if not branch_results:
            warnings.append("Branch section has no N/E/M paths.")
            continue
        chosen_branch = max(
            branch_clocks,
            key=lambda name: (
                branch_clocks[name].measure_index,
                branch_clocks[name].beat,
                branch_clocks[name].seconds,
                BRANCH_ORDER.index(name),
            ),
        )
        endings = list(branch_clocks.items())
        if any(
            abs(branch_clocks[name].beat - branch_clocks[chosen_branch].beat) > 1e-6
            or abs(branch_clocks[name].seconds - branch_clocks[chosen_branch].seconds) > 1e-6
            or branch_clocks[name].bpm != branch_clocks[chosen_branch].bpm
            or branch_clocks[name].scroll != branch_clocks[chosen_branch].scroll
            or branch_clocks[name].gogo != branch_clocks[chosen_branch].gogo
            or branch_clocks[name].measure_beats != branch_clocks[chosen_branch].measure_beats
            or branch_clocks[name].meter_numerator != branch_clocks[chosen_branch].meter_numerator
            or branch_clocks[name].meter_denominator != branch_clocks[chosen_branch].meter_denominator
            or branch_clocks[name].measure_index != branch_clocks[chosen_branch].measure_index
            for name, _ in endings
        ):
            warnings.append(
                f"Branch section {len(branch_sections) + 1} has paths with different timing lengths; "
                f"the {chosen_branch} path (longest definition) is used as the continuation clock."
            )
        branch_sections.append({
            "index": len(branch_sections) + 1,
            "condition": section.get("condition", ""),
            "thresholds": section.get("thresholds", []),
            "raw_condition": section.get("raw_condition", ""),
            "continuation_clock_branch": chosen_branch,
            "branches": branch_results,
        })
        clock.__dict__.update(deepcopy(branch_clocks[chosen_branch].__dict__))
        common.flush_run()

    _analyze_lines(pending_lines, clock, common, warnings)


def _analyze_lines(
    lines: list[_SourceLine],
    clock: _Clock,
    bucket: _MetricsBucket,
    warnings: list[str],
) -> None:
    measure_slots: list[str] = []
    controls: list[_Control] = []
    for source_line in lines:
        line_number = source_line.number
        line, _comment = _split_comment(source_line.text)
        if not line:
            continue
        if line.startswith("#"):
            command_text = line[1:].strip()
            parts = command_text.split(None, 1)
            command = parts[0].upper() if parts else ""
            argument = parts[1].strip() if len(parts) > 1 else ""
            if command in {"BPMCHANGE", "SCROLL", "DELAY", "MEASURE", "GOGOSTART", "GOGOEND", "SECTION"}:
                controls.append(_Control(len(measure_slots), command, argument, line_number))
            continue

        chunks = line.split(",")
        for chunk_index, chunk in enumerate(chunks):
            cleaned = re.sub(r"\s+", "", chunk)
            if cleaned:
                measure_slots.extend(cleaned)
            # Every comma closes the current measure, even when multiple
            # measures are written on one text line.
            if chunk_index < len(chunks) - 1:
                _process_measure(measure_slots, controls, clock, bucket, warnings, incomplete=False)
                measure_slots = []
                controls = []

    if measure_slots or controls:
        if measure_slots:
            warnings.append("A chart measure is missing its terminating comma; the remaining measure was still analyzed.")
        _process_measure(measure_slots, controls, clock, bucket, warnings, incomplete=True)
    bucket.finalize_pending_elapsed()


def _advance_next_measure(clock: _Clock) -> None:
    if clock.next_measure_beats is None:
        return
    clock.measure_beats = clock.next_measure_beats
    clock.next_measure_beats = None
    if clock.next_meter_numerator is not None:
        clock.meter_numerator = clock.next_meter_numerator
        clock.next_meter_numerator = None
    if clock.next_meter_denominator is not None:
        clock.meter_denominator = clock.next_meter_denominator
        clock.next_meter_denominator = None


def _process_measure(
    slots: list[str],
    controls: list[_Control],
    clock: _Clock,
    bucket: _MetricsBucket,
    warnings: list[str],
    *,
    incomplete: bool,
) -> None:
    slot_count = len(slots)
    measure_index = clock.measure_index + 1
    start_seconds = clock.seconds - bucket.pending_elapsed_seconds
    bucket.pending_elapsed_seconds = 0.0
    start_beat = clock.beat
    hits = 0
    gogo_during_measure = False

    controls_by_index: dict[int, list[_Control]] = {}
    for control in controls:
        controls_by_index.setdefault(control.index, []).append(control)

    if slot_count == 0:
        for control in controls_by_index.get(0, []):
            _apply_control_for_measure(control, 0, 0, clock, bucket, warnings)
        if incomplete:
            # Control-only lines at a chart/branch boundary affect the clock
            # but do not create an additional measure.
            # A boundary delay is included in the next measure or final chart duration.
            bucket.pending_elapsed_seconds += clock.seconds - start_seconds
            return
        bucket.flush_run()
        rest_beats = clock.measure_beats
        rest_seconds = 60.0 * rest_beats / clock.bpm if clock.bpm and clock.bpm > 0 else 0.0
        clock.beat += rest_beats
        clock.seconds += rest_seconds
        bucket.add_measure(
            measure_index, 0, rest_beats, clock.seconds - start_seconds, clock.gogo,
            clock.meter_numerator, clock.meter_denominator,
        )
        clock.measure_index += 1
        _advance_next_measure(clock)
        return

    for slot_index in range(slot_count + 1):
        for control in controls_by_index.get(slot_index, []):
            _apply_control_for_measure(control, slot_count, slot_index, clock, bucket, warnings)
        if slot_index >= slot_count:
            continue
        note = slots[slot_index]
        gogo_during_measure = gogo_during_measure or clock.gogo
        event = {
            "measure": measure_index,
            "slot": slot_index,
            "subdivisions": slot_count,
            "beat": _round(clock.beat),
            "seconds": _round(clock.seconds),
            "bpm": _round(clock.bpm) if clock.bpm is not None else None,
            "scroll": _round(clock.scroll),
            "gogo": bool(clock.gogo),
        }
        if note in HIT_TYPES:
            bucket.add_hit(note, event)
            hits += 1
        elif note in ROLL_TYPES or note in BALLOON_TYPES:
            bucket.add_special_start(note, event, warnings)
        elif note == "8":
            bucket.close_special(event, warnings)
        elif note == "0":
            bucket.flush_run()
        else:
            bucket.flush_run()
            warnings.append(f"Measure {measure_index}, slot {slot_index + 1}: unsupported note character {note!r}.")

        step_beats = clock.measure_beats / slot_count
        clock.beat += step_beats
        if clock.bpm is not None and clock.bpm > 0:
            clock.seconds += 60.0 * step_beats / clock.bpm
        gogo_during_measure = gogo_during_measure or clock.gogo

    measure_beats = clock.beat - start_beat
    measure_seconds = clock.seconds - start_seconds
    bucket.add_measure(
        measure_index, hits, measure_beats, measure_seconds, gogo_during_measure,
        clock.meter_numerator, clock.meter_denominator,
    )
    clock.measure_index += 1
    _advance_next_measure(clock)



def _apply_control_for_measure(
    control: _Control,
    slot_count: int,
    slot_index: int,
    clock: _Clock,
    bucket: _MetricsBucket,
    warnings: list[str],
) -> None:
    name = control.command
    argument = control.argument
    if name == "BPMCHANGE":
        bpm = _parse_float(argument)
        if bpm is None or bpm <= 0:
            warnings.append(f"Line {control.line_number}: invalid #BPMCHANGE value {argument!r}.")
            return
        clock.bpm = bpm
        bucket.bpm_change_count += 1
        bucket.bpm_events.append({"measure": clock.measure_index + 1, "slot": slot_index, "bpm": _round(bpm), "beat": _round(clock.beat), "seconds": _round(clock.seconds)})
    elif name == "SCROLL":
        scroll = _parse_float(argument)
        if scroll is None:
            warnings.append(f"Line {control.line_number}: invalid #SCROLL value {argument!r}.")
            return
        clock.scroll = scroll
        bucket.scroll_change_count += 1
        bucket.scroll_events.append({"measure": clock.measure_index + 1, "slot": slot_index, "scroll": _round(scroll), "beat": _round(clock.beat), "seconds": _round(clock.seconds)})
    elif name == "DELAY":
        delay = _parse_float(argument)
        if delay is None:
            warnings.append(f"Line {control.line_number}: invalid #DELAY value {argument!r}.")
            return
        clock.seconds += delay
        bucket.delay_seconds += delay
        bucket.delay_events.append({"measure": clock.measure_index + 1, "slot": slot_index, "seconds": _round(delay), "beat": _round(clock.beat), "time_after_delay": _round(clock.seconds)})
        if delay < 0:
            warnings.append(f"Line {control.line_number}: negative #DELAY moves the analysis clock backwards.")
    elif name == "MEASURE":
        match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*/\s*([+-]?\d+(?:\.\d+)?)\s*", argument)
        if not match:
            warnings.append(f"Line {control.line_number}: invalid #MEASURE value {argument!r}.")
            return
        numerator, denominator = float(match.group(1)), float(match.group(2))
        if denominator == 0 or numerator <= 0 or denominator <= 0:
            warnings.append(f"Line {control.line_number}: #MEASURE must use positive numerator and denominator values.")
            return
        beats = numerator / denominator * 4.0
        if slot_index == 0:
            clock.measure_beats = beats
            clock.meter_numerator = numerator
            clock.meter_denominator = denominator
        else:
            clock.next_measure_beats = beats
            clock.next_meter_numerator = numerator
            clock.next_meter_denominator = denominator
            if slot_index < slot_count:
                warnings.append(f"Line {control.line_number}: #MEASURE appears inside a measure; its time signature is applied to the next measure.")
    elif name == "GOGOSTART":
        if not clock.gogo:
            bucket.gogo_blocks += 1
        clock.gogo = True
    elif name == "GOGOEND":
        clock.gogo = False
    elif name == "SECTION":
        bucket.section_count += 1


def _rhythm_token(token: str) -> str:
    """Return the Don/Ka rhythm identity, deliberately ignoring note size."""
    return {"BD": "D", "BK": "K"}.get(str(token), str(token))


def _rhythm_signature(tokens: list[str]) -> str:
    """Build a Pattern Finder signature from rhythm-only note identities."""
    return _pattern_signature([_rhythm_token(token) for token in tokens])


_ODD_METER_NUMERATORS = {5, 7, 9, 11, 13, 15, 17, 19, 21}


def _meter_fraction(numerator: str, denominator: str) -> Fraction | None:
    try:
        num = Fraction(str(numerator))
        den = Fraction(str(denominator))
        if num <= 0 or den <= 0:
            return None
        return num / den
    except (ValueError, ZeroDivisionError):
        return None


def _meter_family(numerator: str, denominator: str) -> tuple[str, str]:
    fraction = _meter_fraction(numerator, denominator)
    if fraction is None:
        return "other", f"{numerator}/{denominator}"
    normalized = f"{fraction.numerator}/{fraction.denominator}"
    # 3/4 is intentionally exact: 6/8 is a different notated meter.
    if Fraction(str(numerator)) == 3 and Fraction(str(denominator)) == 4:
        return "three_four", normalized
    if fraction.denominator in {4, 8} and fraction.numerator in _ODD_METER_NUMERATORS:
        return "odd", normalized
    return "other", normalized


def _pattern_signature(tokens: list[str]) -> str:
    return "".join(tokens) if all(len(token) == 1 for token in tokens) else "-".join(tokens)


def _round(value: float | None) -> float | None:
    if value is None:
        return None
    result = round(float(value), 6)
    return 0.0 if result == 0 else result


def _format_number(value: float) -> str:
    return f"{_round(value):g}"


def _counter_dict(counter: Counter) -> dict[str, int]:
    return {key: int(counter[key]) for key in sorted(counter)}


def _run_location(run: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "length": len(run),
        "signature": _rhythm_signature([event["type"] for event in run]),
        "note_types": [event["type"] for event in run],
        "big_note_positions": [index for index, event in enumerate(run) if event["type"] in {"BD", "BK"}],
        "big_note_count": sum(1 for event in run if event["type"] in {"BD", "BK"}),
        "start_measure": run[0]["measure"],
        "start_slot": run[0]["slot"],
        "end_measure": run[-1]["measure"],
        "end_slot": run[-1]["slot"],
        "start_beat": run[0]["beat"],
        "end_beat": run[-1]["beat"],
        "start_seconds": run[0]["seconds"],
        "end_seconds": run[-1]["seconds"],
    }
