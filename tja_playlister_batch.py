"""Forgiving text-list parsing and catalog matching for TJAPlaylister."""
from __future__ import annotations

import html
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable


_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*+•·▪▫‣⁃◦●○◆◇■□–—]\s+|\d+\s*[:.)、．-]\s+|\(\s*\d+\s*\)\s+|\[[ xX]\]\s+|#\s*\d+\s*[:.)-]?\s+)")
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MARKDOWN_LINK_RE = re.compile(r"!?\[([^\]]+)\]\([^)]*\)")
_VERSION_ANNOTATIONS = {
    "live", "liveversion", "remix", "remixed", "remaster", "remastered",
    "remasteredversion", "instrumental", "karaoke", "short", "full", "edit",
    "ura", "裏", "newchart", "oldchart", "cover", "version", "arrangement",
}
_METADATA_PREFIXES = (
    "artist:", "album:", "genre:", "bpm:", "duration:", "length:",
    "released:", "release date:", "year:", "difficulty:", "rank:",
    "notes:", "why it fits:", "reason:", "link:", "source:",
)
_NON_SONG_LINE_RE = re.compile(
    r"^(?:here(?:'s| is| are)\b|below (?:is|are)\b|of course\b|"
    r"i(?:'ve| have) (?:put|included|selected)\b|enjoy\b|"
    r"hope (?:you|this)\b|playlist\s*:|track\s*list\s*:|"
    r"top\s+\d+\s+(?:songs|tracks)\b|recommended songs\s*:?)",
    re.IGNORECASE,
)


def _clean_markdown_text(value: str) -> str:
    value = html.unescape(str(value or "")).strip().lstrip("\ufeff")
    value = _MARKDOWN_LINK_RE.sub(r"\1", value)
    value = re.sub(r"<https?://[^>]+>", "", value, flags=re.IGNORECASE)
    value = _URL_RE.sub("", value)
    value = re.sub(r"\s+", " ", value).strip()
    # Remove emphasis / inline-code delimiters while keeping their contents.
    value = re.sub(r"(\*\*|__|~~|`)(.+?)\1", r"\2", value)
    value = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"\1", value)
    value = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", value)
    value = value.strip("`*_~ ")
    # Common non-identity annotations copied from lists and AI responses.
    value = re.sub(r"\s*[\[(](?:BPM|duration|length|genre|difficulty|rank|released?|year)\s*[:=][^\])]*[\])]", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s+", " ", value).strip(" \t|;, ")
    return value


def _is_version_annotation(value: str) -> bool:
    normalized = normalize_batch_title(value)
    if normalized in _VERSION_ANNOTATIONS:
        return True
    return bool(re.fullmatch(r"(?:19|20)\d{2}(?:live|remix|remaster|remastered)?", normalized))


def _title_artist_options(value: str) -> list[dict[str, str]]:
    """Return possible title/artist orientations without assuming list convention."""
    options: list[dict[str, str]] = []

    def add(title: str, artist: str) -> None:
        title = _clean_markdown_text(title)
        artist = _clean_markdown_text(artist)
        if not title or not artist or _is_version_annotation(artist):
            return
        pair = {"title": title, "artist": artist}
        if pair not in options:
            options.append(pair)

    # Explicit "Title by Artist" convention.
    by_match = re.match(r"^(.+?)\s+by\s+(.+)$", value, re.IGNORECASE)
    if by_match:
        add(by_match.group(1), by_match.group(2))

    # Common "Title (Artist)" convention. Version annotations remain part of title.
    paren_match = re.match(r"^(.+?)\s*[\[(]([^()\[\]]{2,})[\])]\s*$", value)
    if paren_match and not _is_version_annotation(paren_match.group(2)):
        add(paren_match.group(1), paren_match.group(2))

    # Both orientations are retained; the catalog decides which side is the title.
    separator_match = re.match(r"^(.+?)\s+(?:[-–—|]|::|:)\s+(.+)$", value)
    if separator_match:
        left, right = separator_match.group(1), separator_match.group(2)
        add(left, right)
        add(right, left)

    return options


def _make_query(line_number: int, display: str, raw_input: str, *, artist: str = "",
                song_title: str = "",
                title_artist_options: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {
        "line_number": line_number,
        "title": display,
        "raw_input": raw_input,
        "artist": artist,
        "song_title": song_title,
        "title_artist_options": list(title_artist_options or []),
    }


def _split_table_row(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|"):
        value = value[:-1]
    return [cell.strip() for cell in value.split("|")]


def _is_table_divider(value: str) -> bool:
    cells = _split_table_row(value)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in cells)


def _header_index(headers: list[str], names: set[str]) -> int | None:
    normalized = [normalize_batch_title(value) for value in headers]
    for index, value in enumerate(normalized):
        if value in names:
            return index
    return None


def _is_noise_line(value: str) -> bool:
    lowered = value.casefold().strip()
    if not lowered:
        return True
    if _NON_SONG_LINE_RE.match(lowered):
        return True
    if len(value) > 18 and re.search(
        r"\b(?:recommendation|recommended because|why it fits|perfect for|great for|"
        r"features? a|known for|this track|this song)\b", lowered
    ):
        return True
    if any(lowered.startswith(prefix) for prefix in _METADATA_PREFIXES):
        return True
    if re.fullmatch(r"(?:playlist|tracklist|song list|songs|tracks|music recommendations)\s*: ?", lowered):
        return True
    # Explanatory prose from AI-generated lists is generally not a track entry.
    if len(value) > 115 and re.search(r"\s", value) and value.endswith((".", "!", "?")):
        return True
    return False


def parse_batch_titles(text: str) -> list[dict[str, Any]]:
    """Extract song queries from common copied lists, Markdown and simple tables.

    JSON and raw HTML documents are intentionally outside this parser's scope.
    The original cleaned line is retained, and possible artist/title splits are
    supplied as hints for catalog-aware matching.
    """
    lines = str(text or "").lstrip("\ufeff").splitlines()
    output: list[dict[str, Any]] = []
    table_columns: tuple[int, int | None] | None = None
    table_width = 0

    for line_number, original in enumerate(lines, start=1):
        raw = original.strip().lstrip("\ufeff")
        if not raw or raw.startswith("```"):
            continue
        if re.fullmatch(r"[\s+|:=\-─━┼]+", raw):
            continue

        if "|" in raw and not raw.startswith("#|"):
            cells = _split_table_row(raw)
            if _is_table_divider(raw):
                continue
            title_index = _header_index(cells, {
                "title", "song", "track", "songtitle", "tracktitle", "name",
            })
            artist_index = _header_index(cells, {
                "artist", "performer", "band", "singer", "composer", "artistname",
            })
            if title_index is not None:
                table_columns = (title_index, artist_index)
                table_width = len(cells)
                continue
            if table_columns is not None and len(cells) >= table_width:
                title_index, artist_index = table_columns
                title = _clean_markdown_text(cells[title_index] if title_index < len(cells) else "")
                artist = _clean_markdown_text(cells[artist_index] if artist_index is not None and artist_index < len(cells) else "")
                if title and not _is_noise_line(title):
                    display = f"{title} — {artist}" if artist else title
                    output.append(_make_query(
                        line_number, display, raw, artist=artist, song_title=title))
                continue

        value = raw
        # Markdown blockquotes and legacy list prefixes can be nested.
        value = re.sub(r"^(?:>\s*)+", "", value).strip()
        if not value.startswith("#|"):
            value = re.sub(r"^#{1,6}\s+", "", value)
        value = re.sub(r"^#\|\s*", "", value)
        previous = None
        while previous != value:
            previous = value
            value = _BULLET_PREFIX_RE.sub("", value, count=1).strip()
        value = _clean_markdown_text(value)
        if not value or _is_noise_line(value):
            continue
        output.append(_make_query(
            line_number,
            value,
            raw,
            title_artist_options=_title_artist_options(value),
        ))

    return output


def normalize_batch_title(value: Any) -> str:
    """Normalize Unicode, case and punctuation while preserving letters/numbers."""
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in value if character.isalnum())


_VARIANT_SUFFIXES = (
    "remasteredversion", "remastered", "remaster", "remixed", "remix",
    "newchart", "oldchart", "autochart", "arrangement", "arranged",
    "arrange", "instrumental", "rechart", "cover", "version", "ura",
    "short", "full", "edit", "liveversion", "live",
)


def _variant_base(value: str) -> str:
    """Remove common chart/version suffixes for review detection, never auto-match."""
    result = value
    changed = True
    while changed and result:
        changed = False
        for suffix in _VARIANT_SUFFIXES:
            if result.endswith(suffix) and len(result) - len(suffix) >= 3:
                result = result[:-len(suffix)]
                result = re.sub(r"(?:19|20)\d{2}$", "", result)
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
    if not song.get("file_stems") and song.get("path"):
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


def _artist_values(song: dict[str, Any]) -> list[str]:
    return _unique_strings((song.get("artist_candidate", ""), song.get("subtitle", "")))


def _comment_values(song: dict[str, Any]) -> list[str]:
    return _unique_strings([
        song.get("comment", ""),
        song.get("artist_candidate", ""),
        *(song.get("comments") or []),
    ])


def _fuzzy_ratio(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    left_compact = normalize_batch_title(left)
    right_compact = normalize_batch_title(right)
    character_ratio = SequenceMatcher(None, left_compact, right_compact, autojunk=False).ratio()
    # Token overlap helps when copied lists append small bits of metadata or
    # punctuation changes word boundaries. Compact normalization is retained
    # for exact matching, but tokenization uses the original text.
    left_tokens = {
        normalize_batch_title(token)
        for token in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", left).casefold())
    } - {""}
    right_tokens = {
        normalize_batch_title(token)
        for token in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", right).casefold())
    } - {""}
    if left_tokens and right_tokens:
        token_ratio = 2 * len(left_tokens & right_tokens) / (len(left_tokens) + len(right_tokens))
    else:
        token_ratio = 0.0
    return max(character_ratio, token_ratio)


def _title_score(query: str, aliases: list[tuple[str, str]]) -> tuple[float, str, bool] | None:
    query_norm = normalize_batch_title(query)
    if not query_norm:
        return None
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
            score = _fuzzy_ratio(query, alias)
            if score > best_score:
                best_score = score
                best_label = "Similar title"

    threshold = 0.72 if len(query_norm) >= 7 else 0.86
    if best_score >= threshold:
        return best_score, best_label, False
    return None


def _artist_match(query_artist: str, song: dict[str, Any]) -> tuple[str, float]:
    """Return exact/fuzzy/mismatch/unknown plus the best artist similarity."""
    expected = normalize_batch_title(query_artist)
    known = _artist_values(song)
    if not expected:
        return "none", 0.0
    if not known:
        return "unknown", 0.0
    best = 0.0
    for value in known:
        candidate = normalize_batch_title(value)
        if candidate == expected:
            return "exact", 1.0
        if len(expected) >= 4 and len(candidate) >= 4:
            best = max(best, _fuzzy_ratio(query_artist, value))
    if best >= 0.86:
        return "fuzzy", best
    return "mismatch", best


def _query_variants(query_item: dict[str, Any]) -> list[tuple[str, str]]:
    """Produce (title, artist) candidates; catalog matching resolves orientation."""
    variants: list[tuple[str, str]] = []
    raw = str(query_item.get("title") or "")
    if raw:
        variants.append((raw, ""))
    explicit_title = str(query_item.get("song_title") or "")
    explicit_artist = str(query_item.get("artist") or "")
    if explicit_title:
        variants.append((explicit_title, explicit_artist))
    for option in query_item.get("title_artist_options") or []:
        title = str(option.get("title") or "")
        artist = str(option.get("artist") or "")
        if title and artist:
            variants.append((title, artist))
    unique: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for title, artist in variants:
        key = (normalize_batch_title(title), normalize_batch_title(artist))
        if key not in seen:
            seen.add(key)
            unique.append((title, artist))
    return unique


def _score_song(query_item: dict[str, Any], song: dict[str, Any]) -> tuple[float, str, bool] | None:
    aliases = _primary_aliases(song)
    best: tuple[float, str, bool] | None = None
    for title, artist in _query_variants(query_item):
        matched_title = _title_score(title, aliases)
        if matched_title is None:
            continue
        title_score, title_label, title_exact = matched_title
        artist_state, artist_score = _artist_match(artist, song)
        if not artist:
            candidate = (title_score, title_label, title_exact)
        elif artist_state == "exact":
            if title_exact:
                candidate = (1.0, "Exact title + artist", True)
            else:
                candidate = (min(0.995, max(0.90, title_score + 0.12)),
                             "Similar title + matching artist", False)
        elif artist_state == "fuzzy":
            if title_exact:
                candidate = (0.97, "Exact title + similar artist", False)
            else:
                candidate = (min(0.94, max(0.86, title_score + artist_score * 0.08)),
                             "Similar title + similar artist", False)
        elif artist_state == "mismatch":
            candidate = (0.93 if title_exact else title_score * 0.90,
                         "Exact title · artist differs" if title_exact else "Similar title · artist differs",
                         False)
        else:  # The catalog has no artist value; retain a strong title match.
            candidate = (title_score, "Exact title (artist not indexed)" if title_exact else title_label,
                         title_exact)
        if best is None or candidate[0] > best[0]:
            best = candidate

    if best is not None:
        return best

    # Comment / artist text is only a weak review clue, never an auto-match.
    raw_query = normalize_batch_title(query_item.get("title", ""))
    comment_score = 0.0
    for value in _comment_values(song):
        comment_norm = normalize_batch_title(value)
        if not comment_norm or not raw_query:
            continue
        if comment_norm == raw_query:
            comment_score = max(comment_score, 0.70)
        elif len(raw_query) >= 5 and len(comment_norm) >= 5:
            if raw_query in comment_norm or comment_norm in raw_query:
                comment_score = max(comment_score, 0.66)
            else:
                score = _fuzzy_ratio(query_item.get("title", ""), value)
                if score >= 0.80:
                    comment_score = max(comment_score, score)
    if comment_score:
        return comment_score, "TJA comment / artist text", False
    return None


def match_batch_titles(text: str, catalog: Iterable[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """Match parsed queries against the indexed catalog and return review groups.

    A single unambiguous exact title match is preselected even when fuzzy
    alternatives are also present. Exact duplicates and artist conflicts still
    require review; fuzzy suggestions are never auto-selected.
    """
    queries = parse_batch_titles(text)
    songs = list(catalog)
    results: list[dict[str, Any]] = []
    max_candidates = max(1, int(limit))

    for query_item in queries:
        scored: list[tuple[float, str, bool, dict[str, Any]]] = []
        for song in songs:
            matched = _score_song(query_item, song)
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
        chosen = scored[:max_candidates]
        exact_count = sum(1 for _score, _label, exact, _song in scored if exact)
        unique_exact = exact_count == 1
        auto = unique_exact and len(chosen) == 1
        status = "auto" if auto else ("review" if chosen else "not_found")
        candidates: list[dict[str, Any]] = []
        for score, label, exact, song in chosen:
            comments = _comment_values(song)
            file_names = _unique_strings(song.get("file_names") or [])
            if not file_names and song.get("path"):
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
                "selected": bool(unique_exact and exact and song.get("playlistable") and song.get("hash")),
            }
            candidates.append(candidate)

        results.append({
            "line_number": query_item["line_number"],
            "query": query_item["title"],
            "raw_input": query_item.get("raw_input", query_item["title"]),
            "artist": query_item.get("artist", ""),
            "status": status,
            "exact_count": exact_count,
            "has_alternative": any(not exact for _score, _label, exact, _song in scored),
            "candidates": candidates,
        })
    return results
