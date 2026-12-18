# TODO

This file tracks planned work that is intentionally not part of the current implementation.

## CHART DNA: expand analysis and DNA Explorer parameters
- [x] Add per-bar time-signature accounting with percentages, dedicated 3/4 and odd-meter aggregates, and an adjustable Chart DNA usage threshold.

The current DNA Explorer indexes triple and quad note signatures. The next major CHART DNA phase should expand the analysis vocabulary and the ways users can query it.

- Add configurable note-sequence lengths beyond triples and quads, including pairs, five-note and six-note sequences, and longer windows where useful.
- Consider additional pattern families: repeated-note runs, alternating Don/Ka sequences, big-note placement, mixed-note ratios, rolls/balloons, and other mechanically meaningful combinations.
- Add query dimensions for density ranges, local density peaks, BPM/tempo context, scroll-speed changes, Go-Go periods, measure position, and branch-specific behavior.
- Preserve exact occurrence locations and chart/course/branch provenance so every match remains explainable and actionable.
- Keep DNA Explorer filters distinct from Tag Finder classification rules while allowing both to consume the same cached chart metrics.
- Prefer deriving new views from existing cached metrics where possible. When stored chart payloads must change, update the analyzer/schema version deliberately and let the cache invalidate and rebuild records safely.
- Add focused tests and representative TJA fixtures for each new parameter before exposing it in the UI.

## CHART DNA: meter detection

- [x] Add a dedicated 3/4 classification, separate from odd-time signatures.
- [x] Port the standalone odd-time scanner's supported numerator/denominator rules and normalized fractions.
- [x] Track total bars, per-meter bar counts, and percentages, with adjustable minimum usage threshold in Chart DNA.
- [x] Add fixtures for mixed meters and #MEASURE changes.

## DNA Explorer: practice-oriented improvements

- [x] Normalize Don and Big Don as the same rhythmic note; likewise Ka and Big Ka for DNA Explorer signatures.
- [x] Preserve note-size mechanics separately in CHART DNA, including per-occurrence note types and big-note positions.
- [x] Derive contiguous dense passages from cached measure NPS, preserving exact measure ranges, peak/average NPS, hit totals, and Go-Go context.
- [x] Expose local density peak locations and grouped high-density measure passages.
- Analyze sustained streams, repeated runs, and Don/Ka alternation in more detail.
- Add easier/harder alternatives and similar-rhythm practice discovery.
- Expand sequence lengths and rhythmic analysis parameters.
- [x] Add DNA Explorer arrange-by controls for chart-level complexity and Don/Ka ratio, plus level/Don-Ka/branch filters and song-card double-click DNA Profile access.
- [ ] Before stamina analysis, distinguish genuinely faster-than-beat note streams using actual TJA note positions/subdivisions and the active BPM/tempo timeline; do not classify ordinary quarter-note beats as streams.
- Continue redesigning grouping and result navigation for larger playlists.
- Add saved arrangements and practice-oriented sorting.

## YataiDON current-song integration

Investigate a future optional integration that can identify the song currently selected or playing in YataiDON and make it available directly inside TJAPlaylister.

- Research supported YataiDON extension points, hooks, IPC, local APIs, events, or other stable ways to obtain the current song and, where available, course/difficulty information.
- Investigate whether Discord Rich Presence exposes useful YataiDON activity metadata (for example, title or track identifiers) and whether it can be read reliably as an optional signal.
- Prefer a supported direct YataiDON integration when available; treat Discord Rich Presence as a possible complementary source rather than assuming it provides authoritative chart identity.
- Match the reported song to the local catalog, including duplicate physical chart copies and ambiguous title/artist matches.
- Explore quick actions such as selecting the current song in the catalog, opening its Chart DNA report, or adding it to the current playlist.
- Make the integration optional and resilient when YataiDON is closed, Discord is unavailable, Rich Presence is disabled, or the activity data is incomplete or stale.
- Do not rely on brittle memory offsets or unsupported injection techniques.

## Quality and release follow-up

- Continue validating the standalone Qt Quick windows at common desktop resolutions and Windows display-scaling settings.
- Keep the ZIP updater's explicit application-file allow-list synchronized with new Python modules and QML components.
- Keep generated analysis data, local databases, backups, and downloaded patch bundles out of Git.

## Add project to website

- Package for release
- Create Demo Reel
- Create TaikoLab Showcase website
- Publish to Github Pages