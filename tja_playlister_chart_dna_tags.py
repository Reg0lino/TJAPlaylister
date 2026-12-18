#!/usr/bin/env python3
"""Explainable, course-level descriptive tags for CHART DNA.

Tags are derived from analyzer metrics and are deliberately not persisted in
source-analysis JSON. This keeps tag-rule changes independent from parser cache
invalidation and lets future Pattern Finder work reuse the same classifier.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

TAG_RULES_VERSION = 3

# These are explicit initial classification rules, not library-relative bands.
# Low/Medium/High overall density labels are intentionally deferred until the
# installed library has been measured and meaningful cutoffs can be calibrated.
MIN_PATTERN_SHARE = 0.40
TRIPLE_RATE_PER_100_HITS = 15.0
QUAD_RATE_PER_100_HITS = 8.0
LONG_STREAM_MIN_LENGTH = 8
BURST_RUN_SHARE = 0.40
DENSITY_PEAK_RATIO = 1.75
NOTE_COLOR_RATIO = 0.65
BIG_NOTE_RATIO = 0.10
ROLL_RATE_PER_100_HITS = 5.0


def _number(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number and abs(number) != float("inf") else default


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _pattern_tokens(signature: str) -> list[str]:
    """Decode analyzer signatures while preserving big-note token types."""
    raw = str(signature or "")
    return raw.split("-") if "-" in raw else list(raw)


def _color(token: str) -> str:
    return "K" if token in {"K", "BK"} else "D"


def _add(
    output: list[dict[str, Any]],
    group: str,
    label: str,
    reason: str,
    evidence: dict[str, Any],
) -> None:
    output.append({
        "group": group,
        "label": label,
        "reason": reason,
        "evidence": evidence,
        "rules_version": TAG_RULES_VERSION,
    })


def build_dense_passages(
    metrics: Mapping[str, Any] | None,
    *,
    threshold_ratio: float = DENSITY_PEAK_RATIO,
) -> list[dict[str, Any]]:
    """Group adjacent measures whose NPS reaches the chart-relative peak threshold.

    The source measure records are already cached by the parser. These passages
    are derived for the current view, so changing this presentation rule does
    not invalidate or rewrite the per-chart analysis cache.
    """
    density = _mapping(_mapping(metrics).get("density"))
    average_nps = _number(density.get("average_measure_nps"), -1.0)
    ratio = _number(threshold_ratio, DENSITY_PEAK_RATIO)
    if average_nps <= 0 or ratio <= 1.0:
        return []

    threshold_nps = average_nps * ratio
    candidates: list[dict[str, Any]] = []
    for raw_measure in density.get("measures") or []:
        measure = _mapping(raw_measure)
        measure_number = int(_number(measure.get("measure"), -1))
        hits = max(0, int(_number(measure.get("hits"))))
        duration = max(0.0, _number(measure.get("duration_seconds")))
        nps = _number(measure.get("nps"), -1.0)
        if measure_number < 1 or hits < 1 or duration <= 0 or nps < threshold_nps:
            continue
        candidates.append({
            "measure": measure_number,
            "hits": hits,
            "duration_seconds": duration,
            "nps": nps,
            "gogo": bool(measure.get("gogo")),
        })

    if not candidates:
        return []

    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for candidate in candidates:
        if current and candidate["measure"] != current[-1]["measure"] + 1:
            groups.append(current)
            current = []
        current.append(candidate)
    if current:
        groups.append(current)

    passages: list[dict[str, Any]] = []
    for group in groups:
        hits = sum(item["hits"] for item in group)
        duration = sum(item["duration_seconds"] for item in group)
        peak = max(group, key=lambda item: (item["nps"], -item["measure"]))
        passages.append({
            "start_measure": group[0]["measure"],
            "end_measure": group[-1]["measure"],
            "measure_count": len(group),
            "hits": hits,
            "duration_seconds": round(duration, 4),
            "average_nps": round(hits / duration, 4) if duration > 0 else None,
            "peak_nps": round(peak["nps"], 4),
            "peak_measure": peak["measure"],
            "peak_ratio": round(peak["nps"] / average_nps, 4),
            "threshold_nps": round(threshold_nps, 4),
            "contains_gogo": any(item["gogo"] for item in group),
            "gogo_measure_count": sum(1 for item in group if item["gogo"]),
        })
    return passages


def classify_chart_metrics(
    metrics: Mapping[str, Any] | None,
    density_calibration: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return stable, explainable tags for one common or branch metric bucket.

    A tag includes the evidence used to assign it and a plain-language reason.
    Missing metrics simply suppress the corresponding inference.
    """
    root = _mapping(metrics)
    notes = _mapping(root.get("notes"))
    streams = _mapping(root.get("streams"))
    density = _mapping(root.get("density"))
    timing = _mapping(root.get("timing"))
    special = _mapping(root.get("special_notes"))
    total_hits = max(0, int(_number(notes.get("total_hits"))))
    tags: list[dict[str, Any]] = []

    # Rhythm vocabulary: classify the dominant structure of overlapping 3/4-hit windows.
    pattern_windows = 0
    alternating = 0
    repeated = 0
    for key in ("triple_patterns", "quad_patterns"):
        patterns = _mapping(streams.get(key))
        for signature, raw_count in patterns.items():
            count = max(0, int(_number(raw_count)))
            tokens = _pattern_tokens(str(signature))
            colors = [_color(token) for token in tokens]
            if count == 0 or not colors:
                continue
            pattern_windows += count
            if all(colors[index] != colors[index - 1] for index in range(1, len(colors))):
                alternating += count
            elif len(set(colors)) == 1:
                repeated += count

    if pattern_windows:
        alternating_share = alternating / pattern_windows
        repeated_share = repeated / pattern_windows
        evidence = {
            "pattern_windows": pattern_windows,
            "alternating_windows": alternating,
            "repeated_color_windows": repeated,
            "alternating_share": round(alternating_share, 4),
            "repeated_share": round(repeated_share, 4),
        }
        if alternating_share >= MIN_PATTERN_SHARE and alternating_share >= repeated_share:
            _add(
                tags, "Rhythm", "Alternating",
                f"{alternating} of {pattern_windows} triple/quad windows ({alternating_share:.0%}) alternate Don and Ka colors.",
                evidence,
            )
        elif repeated_share >= MIN_PATTERN_SHARE:
            _add(
                tags, "Rhythm", "Repeated Hits",
                f"{repeated} of {pattern_windows} triple/quad windows ({repeated_share:.0%}) repeat one note color throughout.",
                evidence,
            )
        else:
            _add(
                tags, "Rhythm", "Mixed",
                f"No single rhythm type reaches {MIN_PATTERN_SHARE:.0%} of the {pattern_windows} counted triple/quad windows.",
                evidence,
            )

    # Streams are normalized by hit count so longer charts do not win by size alone.
    triple_rate = _number(streams.get("triple_rate_per_100_hits"))
    quad_rate = _number(streams.get("quad_rate_per_100_hits"))
    if total_hits and triple_rate >= TRIPLE_RATE_PER_100_HITS:
        _add(
            tags, "Streams", "Triple-heavy",
            f"The chart contains {triple_rate:.1f} overlapping triples per 100 hits (rule: at least {TRIPLE_RATE_PER_100_HITS:g}).",
            {"triples": int(_number(streams.get("triples"))), "hits": total_hits, "rate_per_100_hits": triple_rate},
        )
    if total_hits and quad_rate >= QUAD_RATE_PER_100_HITS:
        _add(
            tags, "Streams", "Quad-heavy",
            f"The chart contains {quad_rate:.1f} overlapping quads per 100 hits (rule: at least {QUAD_RATE_PER_100_HITS:g}).",
            {"quads": int(_number(streams.get("quads"))), "hits": total_hits, "rate_per_100_hits": quad_rate},
        )

    longest_run = int(_number(streams.get("longest_run")))
    long_stream_count = int(_number(streams.get("long_stream_count")))
    if longest_run >= LONG_STREAM_MIN_LENGTH and long_stream_count > 0:
        _add(
            tags, "Streams", "Long Streams",
            f"The longest uninterrupted run is {longest_run} hits; the rule requires a run of at least {LONG_STREAM_MIN_LENGTH}.",
            {"longest_run": longest_run, "long_stream_count": long_stream_count},
        )

    histogram = _mapping(streams.get("run_length_histogram"))
    run_total = sum(max(0, int(_number(value))) for value in histogram.values())
    burst_runs = sum(max(0, int(_number(histogram.get(str(length), 0)))) for length in (3, 4))
    burst_share = burst_runs / run_total if run_total else 0.0
    if run_total and burst_share >= BURST_RUN_SHARE:
        _add(
            tags, "Streams", "Burst-heavy",
            f"{burst_runs} of {run_total} uninterrupted runs ({burst_share:.0%}) are exactly 3–4 hits long.",
            {"burst_runs": burst_runs, "run_count": run_total, "burst_share": round(burst_share, 4)},
        )

    # Density classification is relative to this chart's own measures, not to
    # the whole installed library. Global Low/Medium/High labels wait for calibration.
    average_measure_nps = density.get("average_measure_nps")
    maximum_measure_nps = density.get("maximum_measure_nps")
    average_value = _number(average_measure_nps, -1.0)
    maximum_value = _number(maximum_measure_nps, -1.0)
    measure_count = int(_number(timing.get("measure_count")))
    dense_passages = build_dense_passages(root)
    if measure_count >= 2 and average_value > 0 and maximum_value >= average_value * DENSITY_PEAK_RATIO:
        ratio = maximum_value / average_value
        passage_evidence = dense_passages[:5]
        passage_text = (
            f" {len(dense_passages)} contiguous dense passage(s) meet the threshold."
            if dense_passages else " Detailed passage locations are unavailable in this record."
        )
        _add(
            tags, "Density", "Density Peaks",
            f"The densest measure is {ratio:.2f}× the average measure NPS (rule: at least {DENSITY_PEAK_RATIO:.2f}×)." + passage_text,
            {
                "average_measure_nps": average_value,
                "maximum_measure_nps": maximum_value,
                "peak_ratio": round(ratio, 4),
                "passage_count": len(dense_passages),
                "passages": passage_evidence,
            },
        )

    # Library-relative density bands are enabled only after a whole-library
    # analysis has produced a valid calibration for the current Songs root.
    calibration = _mapping(density_calibration)
    average_nps = _number(density.get("average_nps"), -1.0)
    low_upper = _number(calibration.get("low_upper_nps"), -1.0)
    medium_upper = _number(calibration.get("medium_upper_nps"), -1.0)
    if calibration.get("enabled") and average_nps > 0 and 0 <= low_upper < medium_upper:
        if average_nps <= low_upper:
            density_label = "Low Density"
        elif average_nps <= medium_upper:
            density_label = "Medium Density"
        else:
            density_label = "High Density"
        _add(
            tags, "Density", density_label,
            f"The chart averages {average_nps:.2f} notes per second. The installed library's calibrated cutoffs are Low ≤ {low_upper:.2f} NPS and Medium ≤ {medium_upper:.2f} NPS.",
            {
                "average_nps": average_nps,
                "low_upper_nps": low_upper,
                "medium_upper_nps": medium_upper,
                "calibration_sample_count": int(_number(calibration.get("sample_count"))),
                "calibration_method": str(calibration.get("method") or ""),
            },
        )

    don_ratio = _number(notes.get("don_ratio"))
    ka_ratio = _number(notes.get("ka_ratio"))
    if total_hits and don_ratio >= NOTE_COLOR_RATIO:
        _add(
            tags, "Notes", "Don-heavy",
            f"Don notes make up {don_ratio:.0%} of all hits (rule: at least {NOTE_COLOR_RATIO:.0%}).",
            {"don_ratio": don_ratio, "don_total": int(_number(notes.get("don_total"))), "total_hits": total_hits},
        )
    elif total_hits and ka_ratio >= NOTE_COLOR_RATIO:
        _add(
            tags, "Notes", "Ka-heavy",
            f"Ka notes make up {ka_ratio:.0%} of all hits (rule: at least {NOTE_COLOR_RATIO:.0%}).",
            {"ka_ratio": ka_ratio, "ka_total": int(_number(notes.get("ka_total"))), "total_hits": total_hits},
        )

    big_notes = int(_number(notes.get("big_don"))) + int(_number(notes.get("big_ka")))
    big_ratio = _number(notes.get("big_ratio"))
    if total_hits and big_notes >= 4 and big_ratio >= BIG_NOTE_RATIO:
        _add(
            tags, "Notes", "Big-note Accents",
            f"{big_notes} big notes account for {big_ratio:.0%} of hits (rule: at least 4 big notes and {BIG_NOTE_RATIO:.0%}).",
            {"big_notes": big_notes, "big_ratio": big_ratio, "total_hits": total_hits},
        )

    roll_count = int(_number(special.get("rolls"))) + int(_number(special.get("big_rolls")))
    roll_rate = roll_count * 100 / total_hits if total_hits else 0.0
    if total_hits and roll_rate >= ROLL_RATE_PER_100_HITS:
        _add(
            tags, "Notes", "Roll-heavy",
            f"The chart contains {roll_rate:.1f} roll starts per 100 hits (rule: at least {ROLL_RATE_PER_100_HITS:g}).",
            {"rolls": roll_count, "hits": total_hits, "rate_per_100_hits": round(roll_rate, 4)},
        )
    balloon_count = int(_number(special.get("balloons"))) + int(_number(special.get("kusudama")))
    if balloon_count >= 3:
        _add(
            tags, "Notes", "Balloon-heavy",
            f"The chart contains {balloon_count} balloon/kusudama targets (rule: at least 3).",
            {"balloons": int(_number(special.get("balloons"))), "kusudama": int(_number(special.get("kusudama")))},
        )

    # Mechanics tags are direct interpretations of parser event counts.
    mechanics = (
        ("bpm_changes", "Tempo Changes", "tempo changes"),
        ("scroll_changes", "Scroll Changes", "scroll changes"),
        ("gogo_blocks", "Go-Go Sections", "Go-Go sections"),
    )
    for metric_key, label, description in mechanics:
        count = int(_number(timing.get(metric_key)))
        if count:
            _add(
                tags, "Mechanics", label,
                f"The chart contains {count} {description}.",
                {metric_key: count},
            )

    return tags


__all__ = ["TAG_RULES_VERSION", "classify_chart_metrics"]
