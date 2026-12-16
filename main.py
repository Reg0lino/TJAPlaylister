#!/usr/bin/env python3
"""Launch TJAPlaylister."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QStandardPaths, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine
from PySide6.QtQuickControls2 import QQuickStyle

from tja_playlister_app import TJAPlaylisterBridge

# Keep the QObject bridge and QML engine alive until process shutdown. This
# prevents QML bindings from seeing a cleared Python context object while the
# window and its children are being destroyed.
_KEEPALIVE: list[object] = []


def main() -> int:
    # Use a non-native style so the QML-defined control content/backgrounds
    # are supported consistently on Windows.
    QQuickStyle.setStyle("Basic")
    QCoreApplication.setOrganizationName("Reg0lino")
    QCoreApplication.setApplicationName("TJAPlaylister")
    app = QGuiApplication(sys.argv)
    app.setApplicationDisplayName("TJAPlaylister")
    project_root = Path(__file__).resolve().parent
    app.setWindowIcon(QIcon(str(project_root / "icon.ico")))

    data_location = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    data_location.mkdir(parents=True, exist_ok=True)
    bridge = TJAPlaylisterBridge(data_location)
    # Keep the Python bridge alive through QML teardown. The context property
    # must not become invalid while bindings are being destroyed.
    bridge.setParent(app)
    QQmlEngine.setObjectOwnership(bridge, QQmlEngine.ObjectOwnership.CppOwnership)
    app.aboutToQuit.connect(bridge.prepareForShutdown)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.rootContext().setContextProperty("songsModel", bridge.songs_proxy)
    engine.rootContext().setContextProperty("playlistSongsModel", bridge.playlist_model)
    engine.rootContext().setContextProperty("batchReviewModel", bridge.batch_review_model)
    _KEEPALIVE.extend((bridge, engine))
    qml_path = project_root / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1

    QTimer.singleShot(120, bridge.refreshLibrary)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
