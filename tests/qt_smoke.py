# SPDX-License-Identifier: GPL-3.0-only
"""Run with python3 tests/qt_smoke.py. Only uses the local demo client."""
import os
from pathlib import Path
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest
from orbit.demo import Demo
from orbit.qt import Bridge, HERE, Symbols


class Recorder(Demo):
    def __init__(self):
        super().__init__()
        self.events = []

    def send(self, action, value=None):
        self.events.append((action, value))
        super().send(action, value)


def check():
    app = QGuiApplication(["qt_smoke"])
    client = Recorder()
    bridge = Bridge(client)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("symbol", Symbols())
    engine.setInitialProperties({"link": bridge, "demo": True, "width": 860, "height": 700})
    engine.load(QUrl.fromLocalFile(str(HERE / "Orbit.qml")))
    window, = engine.rootObjects()
    window.requestActivate()
    QTest.qWait(100)

    def point(name):
        def visit(item):
            if not item.isVisible():
                return
            if item.objectName() == name:
                return item
            for child in item.childItems():
                match = visit(child)
                if match is not None:
                    return match

        item = visit(window.contentItem())
        assert item is not None and item.isEnabled(), name
        return item.mapToScene(item.boundingRect().center()).toPoint()

    def click(name):
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point(name))
        QTest.qWait(50)

    def key(code):
        QTest.keyClick(window, code)
        QTest.qWait(10)

    key(Qt.Key_Up)
    assert not client.events
    click("Mando")
    for code in (Qt.Key_Up, Qt.Key_Space, Qt.Key_Return, Qt.Key_Escape):
        key(code)
    assert client.events == [("key", k) for k in ("up", "space", "enter", "back")]
    click("profile")
    key(Qt.Key_Down)
    key(Qt.Key_Return)
    assert client.events[-1] == ("profile", "android"), client.events
    click("Aceptar")
    assert client.events[-1] == ("key", "enter")
    click("typing")
    count = len(client.events)
    for code in (Qt.Key_A, Qt.Key_Space, Qt.Key_B, Qt.Key_Return):
        key(code)
    assert client.events[count:] == [("type", "a b")], client.events
    click("trackpad")
    assert client.events[-1] == ("click", "left")
    start = point("trackpad")
    end = start + QPoint(20, 12)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(window, end)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
    assert client.events[-1] == ("move", (30, 18)), client.events
    click("Subir volumen")
    click("Siguiente")
    click("Ctrl+C")
    assert client.events[-3:] == [("volume", 5), ("media", "Next"), ("key", "copy")]

    click("Equipo")
    click("shareText")
    key(Qt.Key_X)
    click("Desvincular equipo")
    dialog = window.findChild(QObject, "forgetDialog")
    assert dialog.property("visible")
    # Simulate an open file chooser returning a stale selection without opening a portal.
    file_dialog = window.findChild(QObject, "shareDialog")
    file_dialog.setProperty("targetId", client.state["selected"])
    file_dialog.setProperty("selectedFile", QUrl.fromLocalFile(__file__))
    client.send("select", "mobile")
    bridge.update()
    QTest.qWait(100)
    assert not dialog.property("visible")
    assert not window.findChild(QObject, "shareText").property("text")
    file_dialog.accepted.emit()
    assert all(action not in ("file", "unpair") for action, _ in client.events)
    click("Desvincular equipo")
    click("Desvincular")
    assert client.events[-1] == ("unpair", None)
    window.close()
    client.close()
    app.processEvents()


if __name__ == "__main__":
    check()
    print("Qt Quick OK")
