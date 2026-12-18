# Changelog

Notable changes to TJAPlaylister are recorded here. This is a project changelog, not an exhaustive commit log.

## 2026-12-18 — CHART DNA meter detection

### Added
- Per-course and per-branch measure counts for each notated time signature, with percentage-of-bars breakdowns.
- Dedicated 3/4 and odd-meter usage metrics, plus an adjustable percentage threshold in the Chart DNA report.
- Meter changes are applied at the correct measure boundary, including changes declared partway through a measure.

### Fixed
- Corrected the Sprint 1 overlapping-pattern test: the normalized stream D-D-K-D-K contains DDK, DKD, and KDK triples, each once.
- Bumped the analysis schema/analyzer versions so old cached records are rebuilt with meter data.

## 2026-12-18 — Pattern rhythm normalization

### Improved
- Pattern Finder signatures now normalize Don/Big Don to D and Ka/Big Ka to K, so note size no longer splits otherwise identical rhythms.
- CHART DNA retains the original note types and big-note positions/counts on individual run and pattern occurrences, alongside the existing chart-level big-note metrics.
- Analysis schema and analyzer versions were bumped so previously cached chart records are safely reanalyzed under the new signature semantics.
- Added analyzer and Pattern Finder regression coverage for size-independent matching and preserved note-size details.

## 2026-12-18 — Smart Batch Import

### Added
- Format-tolerant batch importing for numbered, bulleted, indented, and Markdown-formatted song lists.
- Artist/title extraction and artist-aware catalog matching.
- Improved fuzzy matching and candidate ranking.
- Regression tests for Smart Import parsing and matching.

### Improved
- Unique exact matches are accepted automatically, even when fuzzy alternatives exist.
- Ambiguous matches remain available for manual review.
- Populate Browser now clears previous catalog filters before displaying batch results.
- Batch review remains open when browser population fails.

## 2026-12-17 — CHART DNA and catalog workflow

### Added
- CHART DNA analysis for physical TJA files, including course-level metrics, branch-aware analysis, note composition, density, timing, special-note mechanics, and triple/quad note-stream patterns.
- Persistent per-chart JSON records validated using source SHA-256 fingerprints, file sizes, schema versions, and analyzer versions.
- A lightweight `analysis_manifest.json` for the last analysis summary and cache coverage, plus separately persisted library density calibration.
- Pattern Finder with explicit scan scopes for selected playlist tracks, the current playlist, selected catalog tracks, and the full library.
- Tag Finder with explainable chart-metric tags and ANY/ALL combination matching.
- A compact DNA action on song cards and separate Pattern Finder / Chart DNA windows.

### Improved
- Matching chart paths can be selected and added to the current playlist without reordering existing entries or duplicating tracks.
- Focused chart scans reuse cached per-chart analyses and do not overwrite whole-library density calibration.
- Batch catalog review and plain-text catalog search.
- Project organization: tests are consolidated under `tests/`, and historical one-time patch scripts and their instructions are kept out of the project root.
- The compact test runner provides a short pass/fail summary, with an option for full unittest traces.
- The ZIP updater now includes the CHART DNA Python modules and standalone QML windows required by the current application.

## Earlier releases

See the Git commit history for changes predating the CHART DNA / catalog workflow update.
