"""Plain-text batch song matching for TJAPlaylister."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Iterable


def parse_batch_titles(text: str) -> list[dict[str, Any]]:
    """Parse one song title per line; ignore blanks, simple bullets and list numbers."""
    output: list[dict[str, Any]] = []
    for line_number, original in enumerate(str(text or "").lstrip("\ufeff").splitlines(), start=1):
        value = original.strip().lstrip("\ufeff").strip()
        if not value or value.startswith("```"):
            continue
        # Drop common ASCII table divider rows rather than treating them as songs.
        if re.fullmatch(r"[\s+|:=\-─━┼]+", value):
            continue
        value = re.sub(r"^#\|\s*", "", value)
        value = re.sub(r"^(?:[-*•]\s+|\d+\s*[.)]\s+)", "", value).strip()
        if value:
            output.append({"line_number": line_number, "title": value})
    return output


def normalize_batch_title(value: Any) -> str:
    """Normalize Unicode, case and punctuation while preserving letters/numbers."""
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in value if character.isalnum())


_VARIANT_SUFFIXES = (
    "remasteredversion", "remastered", "remaster", "remixed", "remix",
    "newchart", "oldchart", "autochart", "arrangement", "arranged",
    "arrange", "instrumental", "rechart", "cover", "version", "ura",
    "short", "full", "edit",
)


def _variant_base(value: str) -> str:
    """Remove common chart/version suffixes for *review detection*, never auto-match."""
    result = value
    changed = True
    while changed and result:
        changed = False
        for suffix in _VARIANT_SUFFIXES:
            if result.endswith(suffix) and len(result) - len(suffix) >= 3:
                result = result[:-len(suffix)]
                changed = True
                break
        if not changed:
            match = re.search(r"(?:auto)?v\d+$|(?:ver|version)\d+$", result)
            if match and match.start() >= 3:
                result = result[:match.start()]
                changed = True
    return result


def _unique_strings(values: Iterable[Any]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw or "").strip()
        key = normalize_batch_title(value)
        if value and key and key not in seen:
            seen.add(key)
            found.append(value)
    return found


def _primary_aliases(song: dict[str, Any]) -> list[tuple[str, str]]:
    aliases: list[tuple[str, str]] = []
    if song.get("title"):
        aliases.append((str(song["title"]), "Exact catalog title"))
    for value in _unique_strings(song.get("tja_titles") or [song.get("tja_title", "")]):
        aliases.append((value, "Exact TJA TITLE"))
    for value in _unique_strings(song.get("file_stems") or []):
        aliases.append((value, "Exact TJA filename"))
    # Older or externally-created catalog rows may not yet have the new arrays.
    if not song.get("file_stems") and song.get("path"):
        from pathlib import Path
        aliases.append((Path(str(song["path"])).stem, "Exact TJA filename"))
    output: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for value, label in aliases:
        norm = normalize_batch_title(value)
        key = (norm, label)
        if norm and key not in seen:
            seen.add(key)
            output.append((value, label))
    return output


def _comment_values(song: dict[str, Any]) -> list[str]:
    return _unique_strings([
        song.get("comment", ""),
        song.get("artist_candidate", ""),
        *(song.get("comments") or []),
    ])


def _score_song(query: str, song: dict[str, Any]) -> tuple[float, str, bool] | None:
    query_norm = normalize_batch_title(query)
    aliases = _primary_aliases(song)

    # Resolve exact aliases in a separate pass so common exact hits avoid the
    # more expensive fuzzy comparisons for the same catalog record.
    for alias, label in aliases:
        if normalize_batch_title(alias) == query_norm:
            return 1.0, label, True

    query_base = _variant_base(query_norm)
    best_score = 0.0
    best_label = "Similar title"
    for alias, _label in aliases:
        alias_norm = normalize_batch_title(alias)
        if not alias_norm:
            continue
        alias_base = _variant_base(alias_norm)
        if query_base and alias_base and query_base == alias_base:
            if best_score < 0.95:
                best_score = 0.95
                best_label = "Version / chart variant"
            continue
        if len(query_norm) >= 5 and len(alias_norm) >= 5:
            score = SequenceMatcher(None, query_norm, alias_norm, autojunk=False).ratio()
            if score > best_score:
                best_score = score
                best_label = "Similar title"

    if best_score >= (0.72 if len(query_norm) >= 7 else 0.86):
        return best_score, best_label, False

    # COMMENT / ARTIST metadata is useful as a review clue, but never strong
    # enough to auto-select a song. Allow close text matches here too, since
    # externally generated lists sometimes contain an artist/mapper credit.
    comment_score = 0.0
    for value in _comment_values(song):
        comment_norm = normalize_batch_title(value)
        if not comment_norm:
            continue
        if comment_norm == query_norm:
            comment_score = max(comment_score, 0.70)
            continue
        if len(query_norm) < 5 or len(comment_norm) < 5:
            continue
        if query_norm in comment_norm or comment_norm in query_norm:
            comment_score = max(comment_score, 0.66)
        else:
            score = SequenceMatcher(None, query_norm, comment_norm, autojunk=False).ratio()
            if score >= 0.80:
                comment_score = max(comment_score, score)
    if comment_score:
        return comment_score, "TJA comment / artist text", False
    return None


def match_batch_titles(text: str, catalog: Iterable[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """Match each input line against the full catalog, returning ordered review groups.

    A single playlistable exact match is automatic and suppresses all weaker
    fuzzy/version alternatives. Multiple exact matches remain review-only;
    fuzzy suggestions are shown only when no exact catalog alias exists.
    """
    queries = parse_batch_titles(text)
    songs = list(catalog)
    results: list[dict[str, Any]] = []
    max_candidates = max(1, int(limit))

    for query_item in queries:
        query = query_item["title"]
        scored: list[tuple[float, str, bool, dict[str, Any]]] = []
        for song in songs:
            matched = _score_song(query, song)
            if matched is None:
                continue
            score, label, exact = matched
            scored.append((score, label, exact, song))

        scored.sort(key=lambda item: (
            -item[0],
            str(item[3].get("title") or "").casefold(),
            str(item[3].get("song_folder") or "").casefold(),
            str(item[3].get("path") or "").casefold(),
        ))
        # Exact catalog aliases always outrank fuzzy/version alternatives.
        # When exact matches exist, review only those exact entries and omit
        # every weaker alternative. A single playlistable exact hit is automatic.
        exact_matches = [item for item in scored if item[2]]
        exact_count = len(exact_matches)
        has_alternative = any(not exact for _score, _label, exact, _song in scored)
        chosen = exact_matches if exact_matches else scored[:max_candidates]
        unique_exact_is_playlistable = (
            exact_count == 1
            and bool(chosen[0][3].get("playlistable"))
            and bool(chosen[0][3].get("hash"))
        )
        auto = unique_exact_is_playlistable
        status = "auto" if auto else ("review" if chosen else "not_found")
        candidates: list[dict[str, Any]] = []
        for score, label, exact, song in chosen:
            comments = _comment_values(song)
            file_names = _unique_strings(song.get("file_names") or [])
            if not file_names and song.get("path"):
                from pathlib import Path
                file_names = [Path(str(song["path"])).name]
            candidate = {
                "identity": str(song.get("identity") or ""),
                "hash": str(song.get("hash") or ""),
                "title": str(song.get("title") or song.get("tja_title") or "(untitled)"),
                "subtitle": str(song.get("subtitle") or ""),
                "song_folder": str(song.get("song_folder") or ""),
                "song_folders": list(song.get("song_folders") or []),
                "file_stems": list(song.get("file_stems") or []),
                "file_names": file_names,
                "tja_titles": list(song.get("tja_titles") or [song.get("tja_title", "")]),
                "comment": str(song.get("comment") or ""),
                "comments": comments,
                "genre": str(song.get("genre") or ""),
                "categories": list(song.get("categories") or [song.get("category") or "Other"]),
                "category": str(song.get("category") or "Other"),
                "playlistable": bool(song.get("playlistable") and song.get("hash")),
                "duplicate_count": int(song.get("duplicate_count") or 1),
                "match_label": label,
                "match_score": round(score * 100),
                "exact": bool(exact),
                "selected": bool(auto and song.get("playlistable") and song.get("hash")),
            }
            candidates.append(candidate)

        results.append({
            "line_number": query_item["line_number"],
            "query": query,
            "status": status,
            "exact_count": exact_count,
            "has_alternative": has_alternative,
            "candidates": candidates,
        })
    return results
