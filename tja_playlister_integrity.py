#!/usr/bin/env python3
"""Core read-only audit and YataiDON playlist-format helpers for TJAPlaylister."""
from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable, Mapping, Sequence
from urllib.parse import quote

VALID_HASH_LENGTHS = {32, 64, 96, 128, 160}
HASH_RE = re.compile(r"^[0-9a-fA-F]+$")
WINDOWS_INVALID_NAME_CHARS = set('<>:"/\\|?*')
PLAYLIST_ROOT_NAME = "TJAPlaylister"
AUXILIARY_SONGS_DIRS = {"ese-version-sorting", "tjaplaylister", "playlists"}

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def read_text_file(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    for encoding in ("utf-8", "cp932", "shift_jis"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def _first(fields: Mapping[str, list[str]], keys: Sequence[str]) -> str:
    for key in keys:
        values = fields.get(key)
        if values:
            return values[0]
    return ""


def clean_yataidon_subtitle(value: str) -> str:
    """Mirror the prefixes YataiDON removes when it parses TJA SUBTITLE."""
    if value.startswith(("++", "--")):
        return value[2:]
    if value.startswith("/ "):
        return value[2:]
    return value


def parse_tja_metadata(path: Path) -> dict:
    """Read TJA metadata through #START only; never parse or alter chart data."""
    text, encoding = read_text_file(path)
    fields: dict[str, list[str]] = defaultdict(list)
    inline_comments: list[str] = []
    courses: list[dict[str, str]] = []
    active_course: dict[str, str] | None = None

    for original_line in text.splitlines():
        line = original_line.strip().lstrip("\ufeff")
        if not line:
            continue
        if line.upper().startswith("#START"):
            break

        body, marker, comment = line.partition("//")
        if marker and comment.strip():
            inline_comments.append(comment.strip())
        body = body.strip()
        if not body or ":" not in body:
            continue

        key, value = body.split(":", 1)
        key = key.strip().upper()
        value = value.strip()
        fields[key].append(value)

        if key == "COURSE":
            active_course = {"course": value}
            courses.append(active_course)
        elif key == "LEVEL" and active_course is not None:
            active_course["level"] = value

    # Prefer English metadata, then the unqualified field, then the first
    # localized field encountered, matching YataiDON's English-or-first UI.
    title_keys = ["TITLEEN", "TITLE"] + [k for k in fields if k.startswith("TITLE") and k not in {"TITLEEN", "TITLE"}]
    subtitle_keys = ["SUBTITLEEN", "SUBTITLE"] + [k for k in fields if k.startswith("SUBTITLE") and k not in {"SUBTITLEEN", "SUBTITLE"}]
    title = _first(fields, title_keys) or path.stem
    subtitle_raw = _first(fields, subtitle_keys)
    subtitle = clean_yataidon_subtitle(subtitle_raw)
    comment_keys = ["COMMENT", "COMMENTEN", "ARTIST", "ARTISTEN"]
    comment_keys += [k for k in fields if k.startswith(("COMMENT", "ARTIST")) and k not in comment_keys]
    comment_field = _first(fields, comment_keys)
    genre = _first(fields, ["GENRE"])

    # Some chart authors put useful attribution after // rather than in
    # SUBTITLE. Keep those strings available as candidates, not as assumed
    # canonical artist metadata.
    artist_candidate = subtitle or comment_field or (inline_comments[0] if inline_comments else "")

    return {
        "title": title,
        "subtitle": subtitle,
        "subtitle_raw": subtitle_raw,
        "comment_field": comment_field,
        "artist_candidate": artist_candidate,
        "genre": genre,
        "wave": _first(fields, ["WAVE"]),
        "fields": dict(fields),
        "inline_comments": inline_comments,
        "courses": courses,
        "encoding": encoding,
    }


def parse_yataidon_song_list_text(text: str) -> list[dict[str, str]]:
    """Emulate YataiDON's song_list reader: first three pipe fields, BOM on hash."""
    entries: list[dict[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if not line:
            continue
        fields = line.split("|")
        if len(fields) < 3:
            continue
        song_hash = fields[0]
        if song_hash.startswith("\ufeff"):
            song_hash = song_hash[1:]
        entries.append({"hash": song_hash, "title": fields[1], "subtitle": fields[2]})
    return entries


def is_valid_combined_hash(value: str) -> bool:
    value = str(value or "")
    return len(value) in VALID_HASH_LENGTHS and bool(HASH_RE.fullmatch(value))


def is_valid_difficulty_hash(value: str) -> bool:
    value = str(value or "")
    return len(value) == 32 and bool(HASH_RE.fullmatch(value))


def combine_difficulty_hashes(values: Iterable[object]) -> str:
    return "".join(str(value or "") for value in values)


def normalize_text(value: str) -> str:
    return " ".join(str(value or "").casefold().split())


def path_key(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path))).casefold()


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_cached_path(stored_path: str, yataidon_root: Path, songs_root: Path) -> Path | None:
    """Resolve YataiDON cache paths while refusing paths outside the Songs root."""
    if not stored_path:
        return None
    normalized = stored_path.replace("\\", os.sep).replace("/", os.sep)
    raw = Path(normalized)
    song_root = songs_root.resolve()
    install_root = yataidon_root.resolve()
    candidates: list[Path] = []

    if raw.is_absolute():
        candidates.append(raw)
    else:
        first = raw.parts[0].casefold() if raw.parts else ""
        if first == song_root.name.casefold():
            candidates.append(install_root / raw)
        candidates.append(song_root / raw)
        candidates.append(install_root / raw)

    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        key = path_key(resolved)
        if key in seen:
            continue
        seen.add(key)
        if _is_within(resolved, song_root) and resolved.is_file():
            return resolved
    return None


def playlist_root_for_songs(songs_root: Path) -> Path:
    """Return the required app-owned playlist root under the YataiDON Songs folder."""
    return Path(songs_root) / PLAYLIST_ROOT_NAME


def iter_tja_catalog_paths(songs_root: Path) -> list[Path]:
    """Enumerate the full playable TJA tree, excluding ESE and app-owned playlist data."""
    songs_root = Path(songs_root)
    found: list[Path] = []
    root_key = path_key(songs_root)
    for current, dirs, files in os.walk(songs_root):
        # These are auxiliary folders only at the Songs root. A nested folder
        # with one of these names may still be a legitimate song collection.
        if path_key(Path(current)) == root_key:
            dirs[:] = [name for name in dirs if name.casefold() not in AUXILIARY_SONGS_DIRS]
        base = Path(current)
        found.extend(base / name for name in files if name.casefold().endswith(".tja"))
    return sorted(found, key=lambda path: os.path.normcase(str(path)).casefold())


def _ese_membership_fields(relative_list_path: str) -> dict[str, str]:
    normalized = str(relative_list_path).replace("\\", "/")
    parts = PurePosixPath(normalized).parent.parts
    return {
        "list_path": PurePosixPath(normalized).as_posix(),
        "platform": parts[0] if len(parts) >= 1 else "",
        "version": parts[1] if len(parts) >= 2 else "",
        "category": "/".join(parts[2:]) if len(parts) >= 3 else "",
    }


def parse_ese_song_list_text(text: str, relative_list_path: str) -> list[dict[str, str]]:
    """Parse valid ESE song_list rows and retain their folder-based memberships.

    Invalid/sentinel hashes and malformed rows are ignored. A song appearing in
    several ESE lists produces several memberships; duplicates inside one list
    are collapsed.
    """
    membership = _ese_membership_fields(relative_list_path)
    output: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        fields = line.split("|")
        if len(fields) < 3:
            continue
        entry = {
            "hash": fields[0].lstrip("\ufeff").strip().casefold(),
            "title": fields[1].strip(),
            "subtitle": fields[2].strip(),
            **membership,
        }
        if not is_valid_combined_hash(entry["hash"]):
            continue
        identity = (entry["hash"], normalize_text(entry["title"]), normalize_text(entry["subtitle"]))
        if identity in seen:
            continue
        seen.add(identity)
        output.append(entry)
    return output


def load_ese_memberships(ese_root: Path) -> list[dict[str, str]]:
    """Load all valid ESE memberships. ESE remains enrichment, never the catalog boundary."""
    ese_root = Path(ese_root)
    entries: list[dict[str, str]] = []
    for list_path in sorted(ese_root.rglob("song_list.txt")):
        text, _encoding = read_text_file(list_path)
        entries.extend(parse_ese_song_list_text(text, list_path.relative_to(ese_root).as_posix()))
    return entries


def enrich_catalog_with_ese(
    catalog_entries: Iterable[Mapping[str, object]],
    ese_entries: Iterable[Mapping[str, object]],
) -> list[dict]:
    """Attach ESE memberships conservatively while retaining the full TJA catalog.

    Prefer exact hash+title+subtitle identity. If a hash identifies only one
    logical catalog entry, a metadata-only variation can still be attached as
    a lower-confidence unique-hash match. When a hash has multiple distinct
    metadata identities, only an exact metadata match is accepted.
    """
    catalog = [dict(item) for item in catalog_entries]
    identities_by_hash: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    for item in catalog:
        hash_value = str(item.get("hash") or "").casefold()
        if not is_valid_combined_hash(hash_value):
            continue
        identities_by_hash[hash_value].add((
            hash_value,
            normalize_text(str(item.get("title") or "")),
            normalize_text(str(item.get("subtitle") or "")),
        ))

    by_identity: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    seen_memberships: set[tuple[tuple[str, str, str], str]] = set()
    for item in ese_entries:
        hash_value = str(item.get("hash") or "").casefold()
        if not is_valid_combined_hash(hash_value):
            continue
        candidates = identities_by_hash.get(hash_value, set())
        if not candidates:
            continue

        ese_identity = (
            hash_value,
            normalize_text(str(item.get("title") or "")),
            normalize_text(str(item.get("subtitle") or "")),
        )
        if ese_identity in candidates:
            target_identity = ese_identity
            match_type = "exact_metadata"
        elif len(candidates) == 1:
            target_identity = next(iter(candidates))
            match_type = "unique_hash"
        else:
            # Same chart hash, multiple distinct local titles/subtitles, and
            # ESE metadata that does not disambiguate them: do not guess.
            continue

        membership = {
            key: str(item.get(key) or "")
            for key in ("list_path", "platform", "version", "category")
        }
        membership["match_type"] = match_type
        marker = (target_identity, membership["list_path"])
        if marker in seen_memberships:
            continue
        seen_memberships.add(marker)
        by_identity[target_identity].append(membership)

    enriched: list[dict] = []
    for item in catalog:
        identity = (
            str(item.get("hash") or "").casefold(),
            normalize_text(str(item.get("title") or "")),
            normalize_text(str(item.get("subtitle") or "")),
        )
        memberships = sorted(
            by_identity.get(identity, []),
            key=lambda value: value["list_path"].casefold(),
        )
        item["ese_memberships"] = memberships
        item["in_ese"] = bool(memberships)
        enriched.append(item)
    return enriched


@dataclass(frozen=True)
class FileFingerprint:
    size: int
    mtime_ns: int


def fingerprint_file(path: Path) -> FileFingerprint:
    stat = path.stat()
    return FileFingerprint(size=stat.st_size, mtime_ns=stat.st_mtime_ns)


def plan_incremental_refresh(
    cached: Mapping[str, FileFingerprint],
    current: Mapping[str, FileFingerprint],
) -> dict[str, list[str]]:
    """Classify catalog paths so only changed/new files need metadata parsing."""
    old_keys, new_keys = set(cached), set(current)
    added = sorted(new_keys - old_keys)
    removed = sorted(old_keys - new_keys)
    changed = sorted(k for k in old_keys & new_keys if cached[k] != current[k])
    unchanged = sorted(k for k in old_keys & new_keys if cached[k] == current[k])
    return {"added": added, "changed": changed, "unchanged": unchanged, "removed": removed}


def song_entry_identity(entry: Mapping[str, object]) -> tuple[str, str, str]:
    return (str(entry.get("hash") or ""), str(entry.get("title") or ""), str(entry.get("subtitle") or ""))


def dedupe_song_entries(entries: Iterable[Mapping[str, object]]) -> list[dict[str, str]]:
    """Deduplicate by the exact identity YataiDON serializes and resolves."""
    output: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for item in entries:
        normalized = {
            "hash": str(item.get("hash") or ""),
            "title": str(item.get("title") or ""),
            "subtitle": str(item.get("subtitle") or ""),
        }
        identity = song_entry_identity(normalized)
        if identity not in seen:
            seen.add(identity)
            output.append(normalized)
    return output


def _validate_song_entry(entry: Mapping[str, object]) -> dict[str, str]:
    row = {
        "hash": str(entry.get("hash") or ""),
        "title": str(entry.get("title") or ""),
        "subtitle": str(entry.get("subtitle") or ""),
    }
    if not is_valid_combined_hash(row["hash"]):
        raise ValueError(f"Invalid or unavailable YataiDON hash: {row['hash']!r}")
    for field in ("title", "subtitle"):
        value = row[field]
        if any(char in value for char in ("|", "\r", "\n")):
            raise ValueError(f"{field} contains a character that cannot be serialized in song_list.txt")
    return row


def build_song_list_text(entries: Iterable[Mapping[str, object]]) -> str:
    """Build UTF-8 song_list content; blank subtitles retain the final pipe."""
    checked = [_validate_song_entry(entry) for entry in entries]
    unique = dedupe_song_entries(checked)
    return "".join(f"{e['hash']}|{e['title']}|{e['subtitle']}\n" for e in unique)


def validate_playlist_name(name: str) -> str:
    # Trim accidental leading/trailing whitespace before filesystem validation.
    # Internal spaces remain valid (for example, "Punk Essentials").
    clean = str(name or "").strip()
    if clean.endswith("."):
        raise ValueError("Playlist name cannot end with a period")
    if not clean or clean in {".", ".."}:
        raise ValueError("Playlist name cannot be empty or a relative path")
    if any(char in clean for char in WINDOWS_INVALID_NAME_CHARS):
        raise ValueError("Playlist name contains a Windows-invalid filename character")
    device_stem = clean.split(".", 1)[0].upper()
    if device_stem in WINDOWS_RESERVED_NAMES:
        raise ValueError("Playlist name is reserved by Windows")
    if any(ord(char) < 32 for char in clean):
        raise ValueError("Playlist name contains a control character")
    return clean


def build_root_box_def() -> str:
    return "#TITLE:TJAPlaylister\n#BOXCOLOR:#F79242\n"


def build_playlist_box_def(name: str, comment: str = "") -> str:
    safe_name = validate_playlist_name(name)
    description = str(comment or "")
    if any(char in description for char in ("\r", "\n")):
        raise ValueError("Playlist description must be a single line")
    lines = [f"#TITLE:{safe_name}", "#BOXCOLOR:#F79242"]
    if description.strip():
        lines.append(f"#BOXEXPLANATION1:{description.strip()}")
    return "\n".join(lines) + "\n"


def parse_box_def_text(text: str) -> dict[str, str]:
    """Read the box.def directives used by TJAPlaylister."""
    parsed: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("#") or ":" not in line:
            continue
        key, value = line[1:].split(":", 1)
        parsed[key.upper()] = value
    return parsed


def build_playlist_payload(name: str, comment: str, entries: Iterable[Mapping[str, object]]) -> dict[str, bytes]:
    safe_name = validate_playlist_name(name)
    return {
        "root_box_def": build_root_box_def().encode("utf-8"),
        "playlist_box_def": build_playlist_box_def(safe_name, comment).encode("utf-8"),
        "song_list": build_song_list_text(entries).encode("utf-8"),
    }


def _stage_bytes(destination: Path, payload: bytes) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        finally:
            raise
    return temp_path


def _restore_file(destination: Path, old_bytes: bytes | None) -> None:
    if old_bytes is None:
        destination.unlink(missing_ok=True)
        return
    restore_temp = _stage_bytes(destination, old_bytes)
    try:
        os.replace(restore_temp, destination)
    finally:
        restore_temp.unlink(missing_ok=True)


def atomic_write_many(files: Mapping[Path, bytes]) -> None:
    """Stage all files first, replace atomically, and roll back on a replace error."""
    staged: dict[Path, Path] = {}
    original: dict[Path, bytes | None] = {}
    committed: list[Path] = []
    try:
        for destination, payload in files.items():
            original[destination] = destination.read_bytes() if destination.is_file() else None
            staged[destination] = _stage_bytes(destination, payload)
        for destination, temp_path in staged.items():
            os.replace(temp_path, destination)
            committed.append(destination)
    except Exception as exc:
        rollback_errors: list[str] = []
        for destination in reversed(committed):
            try:
                _restore_file(destination, original[destination])
            except Exception as rollback_exc:  # pragma: no cover - catastrophic filesystem failure
                rollback_errors.append(f"{destination}: {rollback_exc}")
        detail = f"Playlist save failed and was rolled back: {exc}"
        if rollback_errors:
            detail += "; rollback errors: " + "; ".join(rollback_errors)
        raise OSError(detail) from exc
    finally:
        for temp_path in staged.values():
            temp_path.unlink(missing_ok=True)


def write_playlist_for_test(root: Path, name: str, comment: str, entries: Iterable[Mapping[str, object]]) -> Path:
    """Write one playlist; isolated tests use a temporary root, never a user library."""
    safe_name = validate_playlist_name(name)
    payload = build_playlist_payload(safe_name, comment, entries)
    playlist_dir = root / safe_name
    playlist_dir.mkdir(parents=True, exist_ok=True)
    files = {
        playlist_dir / "box.def": payload["playlist_box_def"],
        playlist_dir / "song_list.txt": payload["song_list"],
    }
    root_box = root / "box.def"
    if not root_box.exists():
        files[root_box] = payload["root_box_def"]
    atomic_write_many(files)
    return playlist_dir


def load_playlists_from_root(root: Path) -> list[dict]:
    """Reload saved playlists from disk; folders/files are the source of truth."""
    root = Path(root)
    if not root.is_dir():
        return []
    playlists: list[dict] = []
    for folder in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name.casefold()):
        box_path = folder / "box.def"
        list_path = folder / "song_list.txt"
        if not box_path.is_file() or not list_path.is_file():
            continue
        box_text, _ = read_text_file(box_path)
        list_text, _ = read_text_file(list_path)
        box = parse_box_def_text(box_text)
        playlists.append({
            "name": box.get("TITLE") or folder.name,
            "folder": folder.name,
            "description": box.get("BOXEXPLANATION1", ""),
            "entries": parse_yataidon_song_list_text(list_text),
        })
    return playlists


def load_playlists_from_songs(songs_root: Path) -> list[dict]:
    """Convenience loader for the required Songs/TJAPlaylister location."""
    return load_playlists_from_root(playlist_root_for_songs(songs_root))


def open_sqlite_readonly(path: Path) -> sqlite3.Connection:
    uri_path = quote(path.resolve().as_posix(), safe="/:")
    return sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True)


def load_song_cache(db_path: Path) -> tuple[list[dict], list[str]]:
    """Read only the YataiDON song_cache table and return records plus column names."""
    connection = open_sqlite_readonly(db_path)
    try:
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "song_cache" not in tables:
            raise ValueError("Database does not contain a song_cache table")
        columns = [r[1] for r in connection.execute("PRAGMA table_info(song_cache)")]
        required = {"path", *(f"hash_{i}" for i in range(5))}
        if not required.issubset(columns):
            raise ValueError("song_cache is missing required columns: " + ", ".join(sorted(required - set(columns))))
        selected = ["path", *(f"hash_{i}" for i in range(5))]
        selected += [c for c in ("mtime", "size", "title", "subtitle", "levels") if c in columns]
        query = "SELECT " + ", ".join(f'"{c}"' for c in selected) + " FROM song_cache"
        records = []
        for row in connection.execute(query):
            record = dict(zip(selected, row))
            record["path"] = str(record.get("path") or "")
            record["hash"] = combine_difficulty_hashes(record.get(f"hash_{i}") for i in range(5))
            records.append(record)
        return records, columns
    finally:
        connection.close()


def analyze_hash_collisions(records: Sequence[dict]) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if is_valid_combined_hash(record.get("hash", "")):
            groups[record["hash"]].append(record)
    collisions = []
    ambiguous_groups = 0
    disambiguable_groups = 0
    for song_hash, candidates in groups.items():
        if len(candidates) < 2:
            continue
        exact_pairs = [(str(x.get("title") or ""), str(x.get("subtitle") or "")) for x in candidates]
        unique_pairs = len(set(exact_pairs))
        is_disambiguable = unique_pairs == len(exact_pairs)
        if is_disambiguable:
            disambiguable_groups += 1
        else:
            ambiguous_groups += 1
        collisions.append({
            "hash": song_hash,
            "path_count": len(candidates),
            "unique_title_subtitle_pairs": unique_pairs,
            "safe_by_exact_title_subtitle": is_disambiguable,
            "records": [
                {"path": x.get("path", ""), "title": x.get("title", ""), "subtitle": x.get("subtitle", ""), "size": x.get("size")}
                for x in candidates
            ],
        })
    collisions.sort(key=lambda x: (-x["path_count"], x["hash"]))
    return {
        "unique_hashes": len(groups),
        "collision_groups": len(collisions),
        "disambiguable_groups": disambiguable_groups,
        "ambiguous_groups": ambiguous_groups,
        "examples": collisions[:100],
    }

def write_playlist_for_songs(
    songs_root: Path,
    name: str,
    comment: str,
    entries: Iterable[Mapping[str, object]],
) -> Path:
    """Write a playlist under Songs\\TJAPlaylister\\<name>, never beside song folders."""
    return write_playlist_for_test(playlist_root_for_songs(songs_root), name, comment, entries)

