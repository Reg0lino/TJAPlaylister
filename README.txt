TJAPlaylister Smart Import UI contract test repair

This corrects one stale test assertion from the earlier Smart Batch Import patch.
The old test expected unique exact matches to be preselected in the review dialog.
The current intended behaviour is to accept a unique exact match immediately and
omit it from the review list. Ambiguous/fuzzy candidates remain available for review.

Run from PowerShell:

powershell -NoProfile -ExecutionPolicy Bypass -File ".\Apply_Smart_Import_UI_Contract_Repair.ps1" -ProjectRoot "C:\!CODE\TJAPlaylister"

The patch modifies only:
tests\test_tja_playlister_smart_import_ui_contract.py

It backs up the original test and runs that focused module. It does not modify
application code, icons, documentation, Git state, or playlists.
