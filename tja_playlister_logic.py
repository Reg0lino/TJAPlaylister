"""Small, Qt-independent helpers shared by TJAPlaylister's catalog and UI bridge."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, MutableSequence

# Fixed display order for the supported Taiko song categories.
TAIKO_CATEGORY_DEFINITIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Pop", ("pop", "pops", "j pop", "jpop", "ポップ", "ポップス")),
    ("Anime", ("anime", "アニメ")),
    ("Vocaloid", ("vocaloid", "ボーカロイド", "ボカロ")),
    ("Children & Folk", (
        "children and folk", "children & folk", "children folk", "children", "folk",
        "どうよう", "童謡", "こどものうた", "子供の歌",
    )),
    ("Variety", ("variety", "バラエティ")),
    ("Classical", ("classical", "クラシック")),
    ("Game Music", ("game music", "game", "ゲームミュージック", "ゲーム")),
    ("Namco Original", (
        "namco original", "namco originals", "namco", "ナムコオリジナル",
    )),
)
OTHER_CATEGORY = "Other"
ALL_CATEGORIES_LABEL = "All Categories"
CATEGORY_OPTIONS = (ALL_CATEGORIES_LABEL,) + tuple(x[0] for x in TAIKO_CATEGORY_DEFINITIONS) + (OTHER_CATEGORY,)
CATEGORY_ORDER = {label: i for i, label in enumerate(CATEGORY_OPTIONS[1:])}

# Playlist sort choices share the catalog sort semantics.
PLAYLIST_SORT_KEYS = frozenset({
    "title", "artist", "modified", "category", "genre",
    "ese version", "song folder", "difficulty",
})

def _category_normalize(value: str) -> str:
    text = str(value or "").casefold().strip()
    text = re.sub(r"^\s*\d+\s*[-_.:)]*\s*", "", text)
    text = text.replace("&", " and ").replace("＋", "+")
    text = re.sub(r"[_.-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def category_from_folder_name(folder_name: str) -> str | None:
    """Return a fixed Taiko category only for a recognized category folder name."""
    normalized = _category_normalize(folder_name)
    if not normalized:
        return None

    # Match the known folder-name vocabulary, not arbitrary ESE labels.
    for label, aliases in TAIKO_CATEGORY_DEFINITIONS:
        for alias in aliases:
            candidate = _category_normalize(alias)
            if normalized == candidate:
                return label
            # Support appended qualifiers while avoiding loose substring matches
            # such as "pop'n music" being treated as the Pop category. Japanese
            # category names are commonly suffixed without a separating space.
            if candidate and normalized.startswith(candidate + " "):
                return label
            if candidate and not alias.isascii() and normalized.startswith(candidate):
                return label
    return None


def classify_tja_category(chart_path: str | Path, songs_root: str | Path) -> str:
    """Classify from the nearest recognized category folder above the chart folder.

    Normal layout is Songs/<collection>/<category>/<song-folder>/<chart>.tja.
    Also accepts charts stored directly inside a category folder. We stop at
    Songs itself so unrelated folders above the library cannot influence it.
    """
    chart = Path(chart_path)
    root = Path(songs_root)
    try:
        relative_parent = chart.parent.relative_to(root)
    except ValueError:
        return OTHER_CATEGORY

    parents = list(relative_parent.parts)
    if not parents:
        return OTHER_CATEGORY

    # The immediate parent of a song folder is normally the category folder.
    # Walk upward from there to support one extra collection nesting level.
    candidates = list(reversed(parents[:-1]))
    # A TJA stored directly in a category folder has no intermediate song folder.
    candidates.append(parents[-1])
    for folder_name in candidates:
        matched = category_from_folder_name(folder_name)
        if matched:
            return matched
    return OTHER_CATEGORY


def normalize_search_query(value: str, minimum_characters: int = 3) -> str:
    query = " ".join(str(value or "").casefold().split())
    return query if len(query) >= max(1, int(minimum_characters)) else ""


def move_list_item(items: MutableSequence[Any], source_index: int, target_index: int) -> bool:
    """Move one item to its final destination index in-place."""
    count = len(items)
    source_index = int(source_index)
    target_index = int(target_index)
    if not (0 <= source_index < count and 0 <= target_index < count):
        return False
    if source_index == target_index:
        return False
    item = items.pop(source_index)
    items.insert(target_index, item)
    return True


def _natural_text_key(value: Any) -> tuple[tuple[int, Any], ...]:
    """Case-insensitive natural sort key (so Song 2 precedes Song 10)."""
    text = str(value or "").casefold()
    pieces = re.split(r"(\d+)", text)
    return tuple((0, int(piece)) if piece.isdigit() else (1, piece) for piece in pieces)


def _primary_value_key(value: Any) -> tuple[tuple[int, Any], ...]:
    if isinstance(value, (int, float)):
        return ((0, float(value)),)
    return _natural_text_key(value)


def catalog_sort_key(row: dict[str, Any], sort_key: str) -> tuple[Any, ...]:
    """Sort by the requested field while keeping unclassified/blank values last.

    Other-category songs always remain at the bottom, regardless of the selected
    arrangement. Within the classified group, records with no value for the
    selected field follow records that have one. Text uses natural ordering so
    embedded numbers sort numerically (e.g. Version 2 before Version 10).
    """
    key = str(sort_key or "title").casefold().replace("_", " ")

    category_values = row.get("categories") or [row.get("category") or OTHER_CATEGORY]
    classified_values = [
        str(value).strip()
        for value in category_values
        if str(value or "").strip().casefold() not in {"other", "unclassified", ""}
    ]
    is_unclassified = 0 if classified_values else 1
    missing_value = False

    if key in {"artist", "subtitle", "artist / subtitle"}:
        primary: Any = str(row.get("subtitle") or "").strip()
        missing_value = not bool(primary)
    elif key in {"modified", "last modified"}:
        raw_modified = row.get("last_modified")
        missing_value = raw_modified in (None, "")
        primary = -float(raw_modified or 0)
    elif key == "genre":
        primary = str(row.get("genre") or "").strip()
        missing_value = not bool(primary)
    elif key in {"category", "categories", "local category"}:
        if classified_values:
            chosen_category = min(
                classified_values,
                key=lambda value: (CATEGORY_ORDER.get(value, len(CATEGORY_ORDER)), value.casefold()),
            )
            rank = CATEGORY_ORDER.get(chosen_category, len(CATEGORY_ORDER))
            primary = rank
        else:
            primary = len(CATEGORY_ORDER)
    elif key in {"ese version", "version"}:
        versions = sorted(row.get("ese_versions") or [], key=str.casefold)
        primary = " | ".join(versions)
        missing_value = not bool(versions)
    elif key in {"ese category", "ese categories"}:
        categories = sorted(row.get("ese_categories") or [], key=str.casefold)
        primary = " | ".join(categories)
        missing_value = not bool(categories)
    elif key in {"song folder", "folder", "path"}:
        folder = str(row.get("song_folder") or "").strip()
        if not folder and row.get("path"):
            folder = str(Path(row.get("path") or "").parent).strip()
        primary = folder
        missing_value = not bool(folder)
    elif key in {"difficulty", "difficulty (hardest first)"}:
        levels: list[int] = []
        for value in str(row.get("levels") or "").split(","):
            try:
                level = int(value.strip())
            except ValueError:
                continue
            if level >= 0:
                levels.append(level)
        missing_value = not bool(levels)
        primary = -(max(levels) if levels else -1)
    else:
        primary = str(row.get("title") or "").strip()
        missing_value = not bool(primary)

    tie = (
        _natural_text_key(row.get("title") or ""),
        _natural_text_key(row.get("subtitle") or ""),
        _natural_text_key(row.get("path") or ""),
    )
    # Keep the tuple shape stable for existing callers: unclassified songs are
    # always last, then missing values for the selected sort field, then value.
    return (is_unclassified, (int(missing_value), _primary_value_key(primary)), tie)


def sort_playlist_entries(
    entries: list[dict[str, Any]],
    catalog_rows: list[dict[str, Any]],
    sort_key: str,
) -> list[dict[str, Any]]:
    """Return playlist entries sorted with the same rules as the song catalog.

    Exact YataiDON identity triples are used to attach local catalog metadata.
    Missing catalog matches remain present and sort as unclassified entries.
    Python's stable sort preserves existing order when sort keys are equal.
    """
    key = str(sort_key or "title").casefold().replace("_", " ")
    if key not in PLAYLIST_SORT_KEYS:
        raise ValueError(f"Unsupported playlist sort key: {sort_key}")

    catalog_by_identity = {
        (
            str(row.get("hash") or ""),
            str(row.get("title") or ""),
            str(row.get("subtitle") or ""),
        ): row
        for row in catalog_rows
    }

    def entry_key(entry: dict[str, Any]) -> tuple[Any, ...]:
        identity = (
            str(entry.get("hash") or ""),
            str(entry.get("title") or ""),
            str(entry.get("subtitle") or ""),
        )
        row = dict(catalog_by_identity.get(identity) or {})
        row["hash"], row["title"], row["subtitle"] = identity
        return catalog_sort_key(row, key)

    return sorted(entries, key=entry_key)
