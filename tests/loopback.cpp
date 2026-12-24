// SPDX-License-Identifier: GPL-3.0-only
// Build against the test headers that match the installed KDE Connect core.
// This is a test-only daemon. KDE's TestDaemon uses exclusively the loopback provider.
#include <QApplication>
#include <QStandardPaths>
#include <QLineEdit>
#include <QTimer>
#include <QClipboard>
#include <QFile>
#include <QDir>
#include <tests/testdaemon.h>

int main(int argc, char **argv) {
    if (!qEnvironmentVariableIsSet("ORBIT_TEST_ISOLATED")) return 1;
    QApplication app(argc, argv);
    QStandardPaths::setTestModeEnabled(true);
    TestDaemon daemon;
    QLineEdit field;
    field.setWindowTitle("Orbit receiver");
    field.setGeometry(50, 50, 440, 100);
    field.show();
    field.activateWindow();
    field.setFocus();
    QObject::connect(&field, &QLineEdit::textChanged, [](const QString& text){
        QFile out(QDir::home().filePath("received"));
        if (out.open(QIODevice::WriteOnly)) out.write(text.toUtf8());
    });
    QObject::connect(QApplication::clipboard(), &QClipboard::dataChanged, [](){
        QFile out(QDir::home().filePath("shared"));
        if (out.open(QIODevice::WriteOnly)) out.write(QApplication::clipboard()->text().toUtf8());
    });
    fprintf(stderr, "LOOPBACK READY %d\n", int(daemon.devices().size()));
    QTimer::singleShot(60000, &app, &QCoreApplication::quit);
    return app.exec();
}
