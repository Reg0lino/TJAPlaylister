TJAPlaylister — DNA Profile Entry UI Fixes
==========================================

Source baseline: Reg0lino/TJAPlaylister, main branch.

Includes:
- DNA action on each available playlist entry.
- DNA action on each DNA Explorer matching-chart result.
- Safe path-to-catalog resolution for Explorer result actions, reusing the
  existing Chart DNA analysis worker and profile window.
- DNA Explorer pattern filter defaults to ALL; TRIPLES and QUADS remain
  individually selectable.
- Repairs the exact adjacent duplicate _on_chart_analysis_progress method
  header shown in the reported local IndentationError.
- Adds a focused UI contract test.

Apply
-----
1. Extract this ZIP into the TJAPlaylister project root.
2. Run from PowerShell in the project root:

   .\.venv\Scripts\python.exe .\Apply_DNA_Profile_Entry_UI_Fixes.py --project-root .

3. Run the test suite:

   .\.venv\Scripts\python.exe .\Run_TJAPlaylister_Tests.py

The patcher checks its expected source anchors before writing, creates
rollback copies under .patch_backups\DNA_Profile_Entry_UI, and parses the
updated Python bridge before finishing. It does not change the Chart DNA
analysis schema or invalidate cached analysis data.
