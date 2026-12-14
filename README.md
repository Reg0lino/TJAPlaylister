# TJAPlaylister

Do you have option paralysis when choosing Taiko charts in large PC builds?

TJAPlaylister is a Windows desktop application for creating and managing playlists for **YataiDON** without copying or moving the original TJA charts or their audio files.

It scans the installed Songs library, provides search and metadata filters, and writes playlists in the `box.def` and `song_list.txt` format used by YataiDON.

## Features

### Song library

- Recursively scans the selected Songs folder for `.tja` charts.
- Uses the complete local Songs tree as the catalog boundary. A chart does **not** need to appear in ESE-Version-Sorting to be shown in the catalog or added to a playlist.
- Reads YataiDON's `song_cache` to obtain chart hashes and display metadata when the database is available.
- Keeps charts without a valid YataiDON hash visible, but marks them as unavailable for playlist export because they cannot be safely represented in `song_list.txt`.
- Groups exact duplicate chart identities while retaining their local file locations.
- Uses a local incremental metadata cache so unchanged TJA headers do not need to be parsed on every scan.

### Search, filters, and sorting

- Search activates after three characters and supports matching across song title, subtitle, genre, folders, and available ESE metadata.
- Optional ESE Platform and Version filters help locate songs by their historical game/version memberships.
- Local Taiko categories are classified from the chart's folder structure, independently of ESE matching.
- The category filter uses this fixed order:
  1. Pop
  2. Anime
  3. Vocaloid
  4. Children & Folk
  5. Variety
  6. Classical
  7. Game Music
  8. Namco Original
  9. Other
- Song lists can be arranged by title, artist/subtitle, modification date, category, genre, ESE version, song folder, or difficulty.
- Missing/unclassified values are kept after populated values for the selected sort.

### Playlist editing

- Create, rename, describe, save, revert, and delete playlists.
- Add selected songs to a playlist and remove individual songs or unload the current playlist's entire draft.
- Reorder tracks by dragging or using the up/down controls.
- A chart can appear in multiple playlists, but duplicate entries are prevented within an individual playlist.
- Playlist order and descriptions are restored from disk when the app starts.
- Leading and trailing whitespace in playlist names is removed before saving.

### Audio and file actions

- Open the folder containing a chart in Windows Explorer.
- Play the chart's associated audio file in the Windows default application.
- The TJA `WAVE:` reference is used first. If it cannot be resolved, the app only uses a safe unambiguous fallback; when multiple audio candidates remain, the user can choose.

### Interface

- Dark interface with Taiko-inspired category colors.
- Global UI zoom with a saved setting.
- Selection, select-visible, and deselect-all controls.
- Large warning dialogs for actions blocked by unsaved changes or other conditions that need the user's attention.

## Playlist storage

Playlists are stored under the selected Songs folder in an app-owned `TJAPlaylister` directory:

```text
Songs/
└── TJAPlaylister/
    ├── box.def
    ├── Punk Essentials/
    │   ├── box.def
    │   └── song_list.txt
    └── Taiko Favorites/
        ├── box.def
        └── song_list.txt
```

Each playlist's `song_list.txt` stores entries in YataiDON's three-field format:

```text
HASH|TITLE|SUBTITLE
```

The app does not copy TJA files or audio into playlist folders. It does not modify the original charts, audio, YataiDON's database, ESE files, or YataiDON Favorites. It writes only its own playlist files plus its own local settings and metadata cache.

## Data sources

TJAPlaylister can work with the local Songs tree on its own. Additional sources provide metadata and enrichment when present:

| Source | Location | Purpose |
|---|---|---|
| Songs library | `<YataiDON folder>\Songs` | Primary catalog of installed TJA charts |
| YataiDON database | One folder above Songs: `scores.db`, otherwise `scores_gen3.db` | Chart hashes and cached YataiDON title/subtitle metadata; opened read-only |
| ESE-Version-Sorting | `Songs\ESE-Version-Sorting` | Optional Arcade/Console, version, and category memberships |

ESE is an enrichment source, not a requirement for catalog inclusion. A local chart without an ESE membership remains part of the library. ESE memberships are retained separately, including when a song belongs to more than one list.

The default Songs path is `I:\YataiDON-Windows\Songs`. The Songs folder can be changed from the application interface. The app remembers the selected path.

## Requirements

- Windows 10 or Windows 11
- Python 3.10 or newer
- PySide6 6.7 or newer, below 7.0

The only third-party runtime dependency is PySide6. Catalog parsing, SQLite access, playlist serialization, audio-file resolution, and tests use the Python standard library.

## Install and run

Open PowerShell in the project directory.

Create and activate a virtual environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the dependencies:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Launch the application:

```powershell
python main.py
```

On first launch, choose the YataiDON `Songs` folder if the default path is not correct. The initial catalog scan can take longer than later scans because the local metadata cache is being populated.

## Run the tests

The test suite uses Python's built-in `unittest` framework. No separate test package is required.

```powershell
python -m unittest discover -v
```

Tests use temporary directories and synthetic TJA/SQLite fixtures. They do not require the user's real YataiDON library.

## Optional read-only audit tools

Two command-line tools are included for diagnosing a local library:

```powershell
python tja_playlister_source_audit.py
python tja_playlister_integrity_audit.py
```

The source audit reports TJA headers, ESE list membership, and YataiDON cache coverage. The integrity audit checks the installed catalog, cached paths and hashes, metadata, and ESE matching. The integrity audit prints a compact summary by default; an optional JSON report can be requested with `--report`:

```powershell
python tja_playlister_integrity_audit.py --report tja_playlister_integrity_report.json
```

Both tools are diagnostic utilities, not required for normal application use. Audit reports should not be committed to the repository.

## Project layout

```text
TJAPlaylister/
├── main.py
├── tja_playlister_app.py
├── tja_playlister_audio.py
├── tja_playlister_catalog.py
├── tja_playlister_integrity.py
├── tja_playlister_logic.py
├── tja_playlister_integrity_audit.py
├── tja_playlister_source_audit.py
├── requirements.txt
├── icon.ico
├── icon.png
├── qml/
│   └── Main.qml
└── test_*.py
```

## Notes

- Keep the app's `TJAPlaylister` playlist folder inside the same Songs directory that YataiDON uses.
- If the YataiDON database is missing, charts can still be scanned, but charts without a usable hash cannot be exported to playlists.
- The app's local settings and metadata cache are stored in the Windows application-local-data directory, not in the Songs library.
