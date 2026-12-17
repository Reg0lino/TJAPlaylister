TJAPlaylister — Batch Catalog Workflow Patch

Apply from the TJAPlaylister project root.

1. Close TJAPlaylister.
2. Extract the contents of this ZIP into C:\!CODE\TJAPlaylister (or your actual project root), preserving the qml folder only if present. This ZIP contains the patcher and a regression test.
3. Open a separate PowerShell window (not the VS Code integrated terminal) and run:

   cd C:\!CODE\TJAPlaylister
   py .\Apply_Batch_Catalog_Workflow.py

The patcher updates only:
- tja_playlister_app.py
- qml\Main.qml

It creates non-overwriting backups beside both files. It preserves existing UTF-8 BOM and LF/CRLF line endings. It does not modify playlist files, YataiDON databases, ESE, Favorites, TJA charts, or audio.

The previous Batch Review / Last Playlist patch must already be installed. If it is not, the patcher exits without changing files.

Optional regression tests (run in the same separate PowerShell window):

   py -m unittest -v test_tja_playlister_batch_catalog_contract test_tja_playlister_batch test_tja_playlister_logic test_tja_playlister_warning_contract

Selected playlist-order arrangement is intentionally not part of this patch; it will be handled separately.
