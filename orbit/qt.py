# SPDX-License-Identifier: GPL-3.0-only
"""Thin Qt Quick adapter. The client owns discovery, validation and transport."""
import os
from pathlib import Path

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon, QImage, QPainter
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).parent

# A small line icon set shared by both palettes. The paths are local constants.
_PATHS = {
    "up": "M5 15l7-7 7 7", "down": "M5 9l7 7 7-7",
    "left": "M15 5l-7 7 7 7", "right": "M9 5l7 7-7 7",
    "back": "M9 4L3 10l6 6M3 10h12q6 0 6 6v3",
    "home": "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10",
    "phone": "M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2M11 18h2",
    "desktop": "M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M12 18v3m-4 0h8",
    "remote": "M7 4q0-2 2-2h6q2 0 2 2v16q0 2-2 2H9q-2 0-2-2ZM10 8a2 2 0 1 1 4 0a2 2 0 1 1-4 0m1 6h2m-2 3h2",
    "reload": "M20 10a8 8 0 1 0-.8 6M20 4v6h-6",
    "speaker": "M3 9h4l5-5v16l-5-5H3ZM16 9q3 3 0 6M19 6q5 6 0 12",
    "mute": "M3 9h4l5-5v16l-5-5H3ZM16 9l6 6M16 15l6-6",
    "plus": "M5 12h14M12 5v14", "minus": "M5 12h14",
    "play": "M7 4l13 8-13 8Z", "pause": "M9 5v14M15 5v14",
    "previous": "M5 5v14M19 5L8 12l11 7Z", "next": "M19 5v14M5 5l11 7-11 7Z",
    "cursor": "M4 3l16 8-7 2-3 7Z",
    "send": "M3 4l19 8-19 8 3-8Zm3 8h16",
    "delete": "M9 5h12v14H9L2 12Zm3 4l6 6m-6 0l6-6",
    "file": "M5 2h9l5 5v15H5Zm9 0v6h5m-10 5h6m-6 4h4",
    "clipboard": "M8 5H5v17h14V5h-3M9 2h6v5H9Zm0 10h6m-6 4h5",
    "bell": "M3 17q3-2 3-8a6 6 0 0 1 12 0q0 6 3 8Zm7 3q2 3 4 0",
    "ping": "M11 12a1 1 0 1 1 2 0a1 1 0 1 1-2 0M8 8q-4 4 0 8m8-8q4 4 0 8M5 5q-7 7 0 14M19 5q7 7 0 14",
    "link": "M9 15l6-6m-4-2 2-2a4.2 4.2 0 1 1 6 6l-2 2m-4 4-2 2a4.2 4.2 0 1 1-6-6l2-2",
    "battery": "M2 7h17v10H2Zm20 3v4M5 10v4m3-4v4m3-4v4",
    "charge": "M14 2L5 14h6l-1 8 9-12h-6Z",
    "note": "M9 17V6l11-3v11M9 17a3.5 3 0 1 1-7 0a3.5 3 0 1 1 7 0M20 14a3.5 3 0 1 1-7 0a3.5 3 0 1 1 7 0",
}


class Symbols(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, name, size, requested):
        key, color = name.split("/")
        side = requested.width() if requested.width() > 0 else 24
        size.setWidth(side)
        size.setHeight(side)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
               f'viewBox="0 0 24 24"><path d="{_PATHS[key]}" fill="none" '
               f'stroke="#{color}" stroke-width="1.9" stroke-linecap="round" '
               f'stroke-linejoin="round"/></svg>')
        image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        QSvgRenderer(svg.encode()).render(painter)
        painter.end()
        return image


class Bridge(QObject):
    changed = Signal()
    notice = Signal(str)

    def __init__(self, client):
        super().__init__()
        self.client = client
        self._state = client.poll()
        self.timer = QTimer(self)
        self.timer.setInterval(90)
        self.timer.timeout.connect(self.update)
        self.timer.start()

    @Property("QVariantMap", notify=changed)
    def snapshot(self):
        return self._state

    def update(self):
        state = self.client.poll()
        if state is not None:
            self._state = state
            self.changed.emit()
        for message in self.client.messages():
            self.notice.emit(message)

    @Slot(str)
    @Slot(str, "QVariant")
    def send(self, action, value=None):
        if action == "clipboard" and getattr(self.client, "direct", False):
            value = QGuiApplication.clipboard().text()
        self.client.send(action, value)

    @Slot(QUrl)
    def file(self, url):
        if url.isLocalFile():
            self.client.send("file", url.toLocalFile())
        else:
            self.notice.emit("Elige un archivo local.")

    @Slot(int, int)
    def move(self, dx, dy):
        self.client.send("move", (dx, dy))


def run(client) -> int:
    app = QGuiApplication(["orbit"])
    app.setApplicationName("Orbit")
    app.setDesktopFileName("io.github.the_cave_dweller.Orbit")
    app.setWindowIcon(QIcon(str(HERE / "orbit.svg")))
    bridge = Bridge(client)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("symbol", Symbols())
    engine.setInitialProperties({
        "link": bridge, "demo": bool(getattr(client, "demo", False)),
        "remote": os.getenv("ORBIT_PAGE") == "mando",
        "width": int(os.getenv("ORBIT_WIDTH", "860")),
        "height": int(os.getenv("ORBIT_HEIGHT", "700")),
    })
    engine.load(QUrl.fromLocalFile(str(HERE / "Orbit.qml")))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    capture = os.getenv("ORBIT_CAPTURE")
    if capture:
        def grab():
            app.exit(0 if window.grabWindow().save(capture, "PNG") else 1)

        QTimer.singleShot(1000, grab)
    return app.exec()
