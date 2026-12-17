TJAPlaylister cleanup package
=============================

1. Close TJAPlaylister if it is running.
2. Extract Cleanup_TJAPlaylister.ps1 anywhere convenient (for example, your Desktop).
3. Open PowerShell and run:

   powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\Desktop\Cleanup_TJAPlaylister.ps1"

   Adjust the path if you extracted it somewhere else.

The script expects the project at:
   C:\!CODE\TJAPlaylister

What it does:
- Moves the ten root-level test files into tests\.
- Adds tests\__init__.py so unittest discovery recurses into tests\.
- Updates the three tests that locate application files relative to themselves.
- Moves the batch patch script, its instructions, ZIP, and payload together into tools\patches\.
- Updates the moved patch script so it still resolves the project root.
- Archives historical patch scripts, including the now-obsolete theme patcher.
- Moves Python, test, and QML backups into archive\backups\ subfolders.
- Updates the README project-layout section.

It does NOT change main.py, application modules, qml\Main.qml, playlist data, or application settings.

Safety:
- It checks expected files and destination conflicts before making changes.
- It preserves UTF-8 BOM status when rewriting text files.
- It records changes and attempts a rollback if an operation fails.
- It does not delete the original backups; it relocates them.

After successful cleanup, run from the project root:

   py -3 -m unittest discover -v

Review the test output before committing the reorganized tree.
