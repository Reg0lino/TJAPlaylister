#!/usr/bin/env python3
"""Fix Sprint 6 path portability and playlist-selection reset checks."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class PatchError(RuntimeError):
    pass


def write_atomic(path: Path, content: str) -> None:
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n",
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def patch_pattern_finder(source: str) -> str:
    old_pattern = re.compile(r"(?m)^(\s*)paths\.append\(str\(candidate\)\)$")
    matches = list(old_pattern.finditer(source))
    new_pattern = re.compile(r"(?m)^\s*paths\.append\(candidate\.as_posix\(\)\)$")
    if matches:
        if len(matches) != 1:
            raise PatchError("Expected exactly one physical-path append in the scope resolver.")
        match = matches[0]
        indent = match.group(1)
        replacement = f"{indent}paths.append(candidate.as_posix())"
        return source[:match.start()] + replacement + source[match.end():]
    if len(list(new_pattern.finditer(source))) == 1:
        return source
    raise PatchError("Could not find the Sprint 6 scope resolver path append.")


def patch_app(source: str) -> str:
    marker = "        self._playlist_rows = []  # Selection belongs to the playlist currently being edited."
    if marker in source:
        return source

    match = re.search(
        r"(?ms)^    def _select_playlist_data\(self, index: int\) -> None:\n(?P<body>.*?)(?=^    def |\Z)",
        source,
    )
    if not match:
        raise PatchError("Could not locate _select_playlist_data() in the app bridge.")
    body = match.group("body")
    anchor = "        self._dirty = False\n        self.dirtyChanged.emit()\n        self._sync_playlist_model()"
    if body.count(anchor) != 1:
        raise PatchError("Could not safely locate the playlist-switch selection reset point.")
    new_body = body.replace(
        anchor,
        "        self._dirty = False\n        self.dirtyChanged.emit()\n"
        + marker + "\n"
        + "        self._sync_playlist_model()",
        1,
    )
    return source[:match.start("body")] + new_body + source[match.end("body"):]


def main() -> int:
    targets = {
        "tja_playlister_pattern_finder.py": patch_pattern_finder,
        "tja_playlister_app.py": patch_app,
    }
    updates: dict[Path, str] = {}
    changed: list[str] = []
    for relative, transform in targets.items():
        path = ROOT / relative
        if not path.is_file():
            raise PatchError(f"Required project file not found: {relative}")
        original = path.read_text(encoding="utf-8")
        updated = transform(original)
        updates[path] = updated
        if updated != original:
            changed.append(relative)

    for path, content in updates.items():
        if content != path.read_text(encoding="utf-8"):
            write_atomic(path, content)

    if changed:
        print("Sprint 6 fixes applied:")
        for name in changed:
            print(f"  UPDATED  {name}")
    else:
        print("Sprint 6 fixes are already present; no files changed.")
    print("Paths returned by Pattern Finder now use portable forward slashes.")
    print("Playlist selection is explicitly cleared when switching playlists.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PatchError as exc:
        print(f"PATCH ABORTED: {exc}")
        raise SystemExit(3)
