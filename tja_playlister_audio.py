"""Resolve the audio file associated with an installed TJA chart."""
from __future__ import annotations

from pathlib import Path

AUDIO_EXTENSIONS = {
    ".wav", ".ogg", ".mp3", ".flac", ".opus", ".m4a", ".aac", ".wma", ".aiff", ".aif"
}


def resolve_chart_audio(chart_path: str | Path, wave_reference: str = "") -> tuple[Path | None, list[Path]]:
    """Return an unambiguous audio file, or candidate files requiring user choice.

    TJA's WAVE field is authoritative. If it is absent or stale, use only audio
    files in the chart's own directory: a unique file is safe, then an exact
    chart-basename match is safe. Multiple unmatched files are returned for an
    explicit user choice rather than guessing from the title or directory order.
    """
    chart = Path(chart_path)
    if not chart.is_file():
        return None, []

    reference = str(wave_reference or "").strip().strip('"').strip("'")
    if reference:
        ref_path = Path(reference.replace("\\", "/"))
        candidates: list[Path] = []
        if ref_path.is_absolute():
            candidates.append(ref_path)
        else:
            candidates.append(chart.parent / ref_path)
            # Some packs store the path relative to the Songs root rather than
            # the chart folder. Try each ancestor, but only exact WAVE targets.
            for parent in chart.parents:
                candidates.append(parent / ref_path)
        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate).casefold()
            if key in seen:
                continue
            seen.add(key)
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if resolved.is_file() and resolved.suffix.casefold() in AUDIO_EXTENSIONS:
                return resolved, []

    try:
        files = sorted(
            (item.resolve() for item in chart.parent.iterdir()
             if item.is_file() and item.suffix.casefold() in AUDIO_EXTENSIONS),
            key=lambda item: item.name.casefold(),
        )
    except OSError:
        return None, []

    if len(files) == 1:
        return files[0], []

    exact_stem = [item for item in files if item.stem.casefold() == chart.stem.casefold()]
    if len(exact_stem) == 1:
        return exact_stem[0], []

    return None, files
