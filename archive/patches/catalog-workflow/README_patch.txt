TJAPlaylister catalog filter patch
===================================

Copy these four files into the matching paths in your project, replacing the
existing versions:

  tja_playlister_app.py
  qml/Main.qml
  tests/test_tja_playlister_batch_catalog_contract.py
  tests/test_tja_playlister_batch_bridge.py

Behavior added:
- SHOW SELECTED temporarily displays all checked catalog entries, overriding
  search, batch, platform, version and category filtering.
- SHOW ALL returns to the previous filter state.
- RESET clears search and all catalog filters, clears batch view, and resets
  the three filter dropdowns. Checked songs are preserved.
- The checked-only view is disabled after a catalog rescan or Songs-root change,
  since those operations rebuild the catalog and clear its selection.

The playlist itself is not modified by either catalog control.

Run focused tests:
  .\.venv\Scripts\python.exe -m unittest tests.test_tja_playlister_batch_bridge tests.test_tja_playlister_batch_catalog_contract -v

Run the full suite with a compact summary using your existing PowerShell test
summary script.

Note: this environment does not have PySide6 installed, so the runtime Qt tests
were not executed here. Python syntax and patch anchors were checked.
