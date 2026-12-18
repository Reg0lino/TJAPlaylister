# TJAPlaylister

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
- Compact **DNA Profile** actions on catalog cards and playlist entries, alongside folder and play actions. DNA Explorer match rows also provide a direct DNA Profile action.
- DNA Explorer and individual Chart DNA open in separate, non-modal Qt Quick windows rather than constrained popup overlays.
- Large warning dialogs for actions blocked by unsaved changes or other conditions that need the user's attention.

### CHART DNA analysis

- Analyzes physical TJA files without modifying the source charts.
- Records chart metadata, course metrics, branch-specific metrics, note composition, density, timing changes, special notes, and detected note-stream patterns.
- Tracks each course/branch's time-signature mix by bar count and percentage, including dedicated 3/4 and odd-meter shares; the Chart DNA view has an adjustable minimum-usage threshold.
- Stores one deterministic JSON record per physical TJA file. Records are validated against the source file's SHA-256 fingerprint, file size, schema version, and analyzer version before reuse.
- Reuses valid cached records on later scans. Changed charts or incompatible analyzer/schema versions are treated as cache misses and reanalyzed.
- Writes a lightweight `analysis_manifest.json` containing cache coverage and the most recent analysis summary. Individual chart JSON records remain authoritative.
- Keeps library density calibration separately in `density_calibration.json`.

### DNA Explorer and Tag Finder

- DNA Explorer aggregates cross-chart triple and quad rhythm signatures, treating Don/Big Don as D and Ka/Big Ka as K while retaining occurrence-level note-size details. Its filter defaults to ALL signatures, with Triples and Quads available individually. Matched chart rows can open that chart's DNA Profile.
- Analysis can be scoped to selected playlist tracks, the current playlist, selected catalog tracks, or the entire library. A whole-library scan is only run when explicitly selected.
- Selected matching charts can be added to the current playlist without changing existing playlist order or adding duplicate entries.
- Tag Finder applies explainable chart-metric classification rules and supports combined tag matching with ANY or ALL logic.
- Focused scans reuse the same per-chart JSON cache. Playlist/catalog scans do not overwrite the saved whole-library density calibration.
- DNA Explorer and individual Chart DNA use independent windows with fixed headers/footers and their own content scrolling.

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

The app does not copy TJA files or audio into playlist folders. It does not modify the original charts, audio, YataiDON's database, ESE files, or YataiDON Favorites. It writes its own playlist files, application settings/catalog cache, and separate CHART DNA analysis cache.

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

The only third-party runtime dependency is PySide6. Catalog parsing, SQLite access, playlist serialization, audio-file resolution, chart analysis, and tests use the Python standard library.

## Install and run

Extract the project folder to a location you want to keep, then double-click **`Launch_TJAPlaylister.bat`**. Use that launcher for normal use instead of opening `main.py` directly.

On first launch, the launcher:

- Creates the project's `.venv` if it does not exist.
- Installs PySide6 into that environment, and only reinstalls dependencies when `requirements.txt` changes.
- Creates or refreshes a **TJAPlaylister** shortcut on the actual Windows Desktop folder, including redirected or OneDrive-backed Desktops. The shortcut uses `icon.ico` and launches the same updater-aware batch file.
- Checks GitHub for updates and asks before applying one. An unavailable connection does not prevent the local app from starting.

The updater protects local data. For a Git checkout, it only pulls on a clean `main` branch and only when the update is a fast-forward. For a ZIP installation, it updates an explicit list of application files, including the CHART DNA modules and standalone QML windows. Neither path replaces `.venv`, the YataiDON Songs folder, playlists, local databases, or local analysis records.

After launch, choose the YataiDON `Songs` folder if the default path is not correct. The initial catalog scan can take longer than later scans because the local metadata cache is being populated.

### Manual / developer launch

The automatic launcher is recommended for everyday use. To run manually from PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Run the tests

The test suite uses Python's built-in `unittest` framework. No separate test package is required. From PowerShell in the project root:

```powershell
.\.venv\Scripts\python.exe .\Run_TJAPlaylister_Tests.py
```

Use `--full-trace` for verbose per-test output, or pass unittest module names to run focused tests. Tests use temporary directories and synthetic TJA/SQLite fixtures; they do not require the user's real YataiDON library.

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

Both tools are diagnostic utilities, not required for normal use. Audit reports should not be committed to the repository.

## Project layout

```text
TJAPlaylister/
|-- main.py
|-- tja_playlister_app.py
|-- tja_playlister_analysis.py
|-- tja_playlister_analysis_manifest.py
|-- tja_playlister_analysis_store.py
|-- tja_playlister_chart_dna.py
|-- tja_playlister_chart_dna_tags.py
|-- tja_playlister_pattern_actions.py
|-- tja_playlister_pattern_finder.py
|-- tja_playlister_catalog.py
|-- tja_playlister_batch.py
|-- tja_playlister_integrity.py
|-- tja_playlister_integrity_audit.py
|-- tja_playlister_source_audit.py
|-- qml/
|   |-- Main.qml
|   |-- PatternFinderWindow.qml
|   |-- ChartDnaWindow.qml
|   `-- DnaFlatButton.qml
|-- tests/
|   |-- __init__.py
|   `-- test_*.py
|-- tools/
|   `-- patches/
|-- archive/
|   `-- patches/
|       |-- chart-dna/
|       |-- cleanup/
|       `-- catalog-workflow/
|-- Run_TJAPlaylister_Tests.py
|-- Launch_TJAPlaylister.bat
|-- Update-TJAPlaylister.ps1
|-- Install_TJAPlaylister_Dependencies.ps1
|-- Create_Desktop_Shortcut.ps1
|-- requirements.txt
|-- README.md
|-- CHANGELOG.md
|-- TODO.md
|-- icon.ico
`-- icon.png
```

## Notes

- Keep the app's `TJAPlaylister` playlist folder inside the same Songs directory that YataiDON uses.
- If the YataiDON database is missing, charts can still be scanned, but charts without a usable hash cannot be exported to playlists.
- The app's settings and catalog metadata cache are stored in the Windows application-local-data directory, not in the Songs library.
- CHART DNA records, `analysis_manifest.json`, and `density_calibration.json` are stored in the project-root `tja_analysis\` directory. This generated cache is excluded from Git by `.gitignore`; it is separate from the YataiDON Songs folder.
