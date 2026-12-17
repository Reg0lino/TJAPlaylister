from __future__ import annotations

import ast
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "tja_playlister_app.py"

OLD = '''            scope_label,
            persist_calibration,
            logical_song_count,
        )
        worker.moveToThread(thread)
'''
NEW = '''            scope_label,
            persist_calibration=persist_calibration,
            logical_song_count=logical_song_count,
        )
        worker.moveToThread(thread)
'''


def main() -> int:
    if not APP.is_file():
        print(f"ERROR: Could not find {APP.name} beside this patcher.")
        return 1

    source = APP.read_text(encoding="utf-8")

    if NEW in source:
        print("Sprint 6 Fix 2 is already applied; no changes made.")
        return 0

    count = source.count(OLD)
    if count != 1:
        print(
            "ERROR: Expected to find exactly one PatternFinderWorker call block, "
            f"but found {count}. No changes made."
        )
        print("The app file may differ from the expected Sprint 6 version.")
        return 1

    updated = source.replace(OLD, NEW, 1)
    try:
        compile(updated, str(APP), "exec")
    except SyntaxError as exc:
        print(f"ERROR: The proposed edit did not compile: {exc}")
        return 1

    temp = APP.with_suffix(APP.suffix + ".tmp")
    try:
        temp.write_text(updated, encoding="utf-8", newline="")
        os.replace(temp, APP)
    finally:
        if temp.exists():
            temp.unlink()

    print("Applied Sprint 6 Fix 2 to tja_playlister_app.py.")
    print("The worker now receives persist_calibration and logical_song_count by name.")
    print("Behavior is unchanged: only the library scope persists calibration.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
