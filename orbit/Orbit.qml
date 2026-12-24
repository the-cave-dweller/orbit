// SPDX-License-Identifier: GPL-3.0-only
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: app
    required property var link
    property bool demo: false
    property bool remote: false
    readonly property var stateData: link.snapshot
    readonly property var device: stateData.devices.find(d => d.id === stateData.selected) || ({})
    readonly property string activeId: stateData.selected
    onActiveIdChanged: {
        if (shareText) shareText.clear()
        if (typing) typing.clear()
        if (confirm && confirm.visible) confirm.close()
        if (chooser && chooser.visible) chooser.targetId = ""
    }
    readonly property bool connected: Boolean(device.paired && device.online && !stateData.error)
    readonly property bool android: stateData.profile === "android"
        || (stateData.profile === "auto" && ["phone","smartphone","tablet","tv"].includes(device.type))
    readonly property bool wide: width >= 680
    readonly property bool dark: Application.styleHints.colorScheme === Qt.ColorScheme.Dark
    readonly property color ink: dark ? "#f3f3fe" : "#1b1c38"
    readonly property color subdued: dark ? "#bebdd4" : "#5a5b73"
    readonly property color surface: dark ? "#222235" : "#ffffff"
    readonly property color raised: dark ? "#303047" : "#eff0f9"
    readonly property color borderColor: dark ? "#3b3c56" : "#dfdfef"
    readonly property color accent: dark ? "#b2aaff" : "#493ada"
    readonly property color tint: dark ? "#302a64" : "#e6e4ff"
    readonly property color accentText: dark ? "#191340" : "#ffffff"
    readonly property color danger: dark ? "#ffaba4" : "#ad3029"
    readonly property int gutter: wide ? 24 : 12
    readonly property real maxContent: Math.min(900, width - 2*gutter)
    title: "Orbit"
    color: dark ? "#151526" : "#f5f5fb"
    minimumWidth: 320
    minimumHeight: 400
    visible: true

    function has(cap) {
        return connected && stateData.caps.includes(cap)
    }
    function key(code) {
        if (has("input")) link.send("key", code)
    }
    function switchPage(showRemote) {
        remote = showRemote
        viewport.forceActiveFocus()
        viewport.contentY = 0
    }

    component Copy: Text {
        color: app.ink
        textFormat: Text.PlainText
        font.pixelSize: 14
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    component Note: Copy {
        color: app.subdued
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        Layout.fillWidth: true
        lineHeight: 1.14
    }
    component Glyph: Image {
        property string glyph
        property color tone: app.ink
        property int side: 20
        source: glyph ? "image://symbol/" + glyph + "/" + tone.toString().slice(1) : ""
        sourceSize: Qt.size(side * Screen.devicePixelRatio, side * Screen.devicePixelRatio)
        width: side
        height: side
        Layout.preferredWidth: side
        Layout.preferredHeight: side
    }
    component Cmd: AbstractButton {
        id: cmd
        objectName: hint || text
        property string symbol
        property bool main: false
        property bool bare: false
        property bool roundKey: false
        property string hint: ""
        property color fg: main ? app.accentText : app.ink
        property color bg: main ? app.accent : bare ? "transparent" : app.raised
        implicitWidth: Math.max(44, row.implicitWidth + (text ? 24 : 0))
        implicitHeight: 44
        hoverEnabled: true
        Accessible.name: hint || text
        ToolTip.visible: hovered && hint && !text
        ToolTip.text: hint
        ToolTip.delay: 650
        autoRepeatDelay: 420
        autoRepeatInterval: 100
        opacity: enabled ? 1 : 0.42
        background: Rectangle {
            radius: cmd.roundKey ? height / 2 : 12
            color: cmd.down ? Qt.tint(cmd.bg, "#274c3eda")
                : cmd.hovered && cmd.enabled ? Qt.tint(cmd.bg, "#164c3eda") : cmd.bg
            border.width: cmd.visualFocus ? 2 : 0
            border.color: cmd.main ? app.ink : app.accent
        }
        contentItem: Item {
            RowLayout {
                id: row
                anchors.centerIn: parent
                spacing: 7
                Glyph { glyph: cmd.symbol; visible: !!glyph; tone: cmd.fg; side: cmd.text ? 18 : 21 }
                Copy {
                    visible: !!cmd.text
                    text: cmd.text
                    color: cmd.fg
                    font.weight: Font.DemiBold
                    font.pixelSize: 14
                    Layout.maximumWidth: Math.max(1, cmd.width - (cmd.symbol ? 35 : 10))
                }
            }
        }
    }
    component Panel: Rectangle {
        id: panel
        default property alias items: column.data
        property int inset: app.remote ? 14 : 16
        implicitHeight: column.implicitHeight + 2 * inset
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        radius: 20
        color: app.surface
        border.color: app.borderColor
        ColumnLayout {
            id: column
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: panel.inset }
            spacing: app.remote ? 10 : 12
        }
    }
    component Heading: Copy {
        Layout.fillWidth: true
        font.pixelSize: 17
        font.weight: Font.DemiBold
    }
    component Entry: TextField {
        id: entry
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: 44
        font.pixelSize: 14
        color: app.ink
        leftPadding: 12
        rightPadding: 12
        placeholderTextColor: app.subdued
        selectByMouse: true
        background: Rectangle {
            radius: 11
            color: app.color
            border.color: entry.activeFocus ? app.accent : app.borderColor
            border.width: entry.activeFocus ? 2 : 1
        }
    }
    component Picker: ComboBox {
        id: picker
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: 44
        leftPadding: 12
        rightPadding: 34
        contentItem: Copy { text: picker.displayText; font.weight: Font.DemiBold }
        indicator: Glyph {
            glyph: "down"; side: 16
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: 12
        }
        background: Rectangle {
            radius: 12
            color: app.raised
            border.color: picker.visualFocus ? app.accent : "transparent"
        }
        delegate: ItemDelegate {
            id: pickerEntry
            required property int index
            width: picker.width
            height: 46
            contentItem: Copy { text: picker.textAt(pickerEntry.index) }
            background: Rectangle {
                color: pickerEntry.index === picker.highlightedIndex ? app.tint : app.surface
            }
        }
        popup: Popup {
            y: picker.height
            width: picker.width
            implicitHeight: Math.min(245, contentItem.implicitHeight + 4)
            margins: 4
            padding: 2
            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: picker.popup.visible ? picker.delegateModel : null
                currentIndex: picker.highlightedIndex
                ScrollBar.vertical: ScrollBar {}
            }
            background: Rectangle { color: app.surface; border.color: app.borderColor }
        }
    }

    header: Rectangle {
        color: app.surface
        height: bar.implicitHeight + 22
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: app.borderColor }
        ColumnLayout {
            id: bar
            anchors.centerIn: parent
            width: app.maxContent
            spacing: 9
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Image { source: "orbit.svg"; sourceSize: Qt.size(64,64); Layout.preferredWidth: 32; Layout.preferredHeight: 32 }
                Copy { text: "Orbit"; font.pixelSize: 21; font.weight: Font.Bold }
                Copy {
                    visible: app.demo
                    text: app.width < 350 ? "Prueba" : "Modo de prueba"
                    font.pixelSize: 12
                    Layout.minimumWidth: 0
                    color: app.accent
                    font.weight: Font.DemiBold
                }
                Item { Layout.fillWidth: true }
                Copy {
                    visible: app.wide && !!app.stateData.local
                    text: app.stateData.local
                    color: app.subdued
                    Layout.maximumWidth: Math.max(30, app.width - 570)
                }
                Cmd { symbol: "reload"; hint: "Buscar equipos"; bare: true; onClicked: app.link.send("refresh") }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: app.wide ? 2 : 1
                columnSpacing: 24
                rowSpacing: 10
                RowLayout {
                    spacing: 9
                    Layout.fillWidth: true
                    Picker {
                        id: destination
                        Accessible.name: "Equipo de destino"
                        model: app.stateData.devices
                        textRole: "name"
                        currentIndex: app.stateData.devices.findIndex(d => d.id === app.stateData.selected)
                        displayText: app.device.name || (count ? "Elige equipo" : "Sin equipos")
                        enabled: count > 0
                        onActivated: index => app.link.send("select", app.stateData.devices[index].id)
                    }
                    Rectangle {
                        visible: !!app.device.id && !app.stateData.error
                        implicitWidth: 8; implicitHeight: 8; radius: 4
                        color: app.connected ? (app.dark ? "#c6f75c" : "#56840a") : app.device.online ? "#da9232" : app.subdued
                    }
                    Copy {
                        visible: !!app.device.id && !app.stateData.error
                        text: app.device.incoming ? "Solicitud" : app.device.outgoing ? "Esperando"
                            : !app.device.online ? "Sin conexión" : app.device.paired ? "En línea" : "Sin vincular"
                        font.pixelSize: 13
                        color: app.subdued
                    }
                    RowLayout {
                        visible: app.connected && app.stateData.battery >= 0
                        spacing: 4
                        Glyph { glyph: app.stateData.charging ? "charge" : "battery"; side: 19; tone: app.accent }
                        Copy { text: app.stateData.battery + "%"; font.pixelSize: 13 }
                    }
                }
                Rectangle {
                    Layout.preferredWidth: 246
                    Layout.minimumWidth: 0
                    Layout.fillWidth: !app.wide
                    Layout.preferredHeight: 50
                    radius: 15; color: app.raised
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 3
                        spacing: 2
                        Repeater {
                            model: ["Equipo", "Mando"]
                            Cmd {
                                required property int index
                                required property string modelData
                                Layout.fillWidth: true
                                Layout.preferredWidth: 100
                                text: modelData; symbol: index ? "remote" : "desktop"
                                main: app.remote === Boolean(index)
                                bare: !main
                                onClicked: app.switchPage(Boolean(index))
                            }
                        }
                    }
                }
            }
        }
    }

    Flickable {
        id: viewport
        anchors.fill: parent
        contentWidth: width
        contentHeight: body.implicitHeight + 32
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: body
            width: app.maxContent
            anchors.horizontalCenter: parent.horizontalCenter
            y: 16
            spacing: 14
            Panel {
                visible: !!app.stateData.error || (!app.remote && !app.device.id)
                Layout.maximumWidth: 568
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: app.remote ? 0 : Math.max(0, (viewport.height - implicitHeight - 60) / 2)
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    implicitWidth: 68; implicitHeight: 68; radius: 34; color: app.tint
                    Glyph { anchors.centerIn: parent; glyph: "ping"; side: 34; tone: app.accent }
                }
                Heading {
                    horizontalAlignment: Text.AlignHCenter
                    text: app.stateData.error ? "Conexión no disponible" : "Busca un equipo cercano"
                }
                Note {
                    text: app.stateData.error || "Abre KDE Connect en el otro equipo y conecta ambos a la misma red Wi-Fi."
                    horizontalAlignment: Text.AlignHCenter
                }
                Cmd {
                    Layout.alignment: Qt.AlignHCenter
                    text: app.stateData.error ? "Reintentar" : "Buscar equipos"
                    main: true; symbol: "reload"
                    onClicked: app.link.send("refresh")
                }
            }
            ColumnLayout {
                visible: !app.remote && !!app.device.id && !app.stateData.error
                Layout.fillWidth: true
                Layout.maximumWidth: 640
                Layout.alignment: Qt.AlignHCenter
                spacing: 14
                Panel {
                    RowLayout {
                        Layout.fillWidth: true; spacing: 14
                        Rectangle {
                            implicitWidth: 56; implicitHeight: 56; radius: 18; color: app.tint
                            Glyph {
                                anchors.centerIn: parent; side: 29; tone: app.accent
                                glyph: ["phone","tablet"].includes(app.device.type) ? "phone" : "desktop"
                            }
                        }
                        ColumnLayout {
                            spacing: 3
                            Heading { text: app.device.name || ""; font.pixelSize: 20; Layout.minimumWidth: 0 }
                            Note {
                                text: app.device.paired ? app.device.online ? "Vinculado y en línea" : "Vinculado · Sin conexión"
                                   : app.device.incoming ? "Solicitud de vinculación"
                                   : app.device.outgoing ? "Confirma en el otro equipo" : "Disponible para vincular"
                            }
                        }
                        Cmd {
                            visible: app.connected && app.wide
                            symbol: "remote"; text: "Abrir mando"; main: true
                            onClicked: app.switchPage(true)
                        }
                    }
                    Note {
                        visible: !app.device.paired || !app.device.online
                        text: !app.device.online ? "Abre KDE Connect en el otro equipo y comprueba que ambos estén en la misma red."
                            : app.device.key ? "Comprueba que el código coincida en ambos equipos."
                            : "Vincula solo equipos de confianza. Confirma la solicitud en ambos dispositivos."
                    }
                    Copy {
                        visible: !!app.device.key && !app.device.paired
                        Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone
                        font.pixelSize: 19; font.weight: Font.Bold; color: app.accent
                        text: app.device.key || ""
                    }
                    RowLayout {
                        visible: !app.device.paired && !!app.device.online && !app.device.outgoing
                        Cmd {
                            visible: !!app.device.incoming; text: "Rechazar"
                            Layout.fillWidth: true; onClicked: app.link.send("reject")
                        }
                        Cmd {
                            text: app.device.incoming ? "Aceptar" : "Vincular equipo"
                            symbol: "link"; main: true; Layout.fillWidth: true
                            onClicked: app.link.send(app.device.incoming ? "accept" : "pair")
                        }
                    }
                    Cmd {
                        visible: !!app.device.outgoing && !app.device.paired
                        text: "Cancelar solicitud"
                        Layout.fillWidth: true; onClicked: app.link.send("reject")
                    }
                    Cmd {
                        visible: app.connected && !app.wide; symbol: "remote"; text: "Abrir mando"
                        Layout.fillWidth: true; main: true; onClicked: app.switchPage(true)
                    }
                }
                Panel {
                    visible: app.connected
                    Heading { text: "Compartir" }
                    RowLayout {
                        Entry {
                            id: shareText
                            objectName: "shareText"
                            placeholderText: "Texto o enlace"
                            enabled: app.has("share")
                            onAccepted: if (shareBtn.enabled) shareBtn.click()
                        }
                        Cmd {
                            id: shareBtn
                            symbol: "send"; hint: "Enviar texto o enlace"
                            main: true
                            enabled: app.has("share") && shareText.text.trim().length > 0
                            onClicked: { app.link.send("share", shareText.text); shareText.clear() }
                        }
                    }
                    GridLayout {
                        columns: app.wide ? 2 : 1; rowSpacing: 8; columnSpacing: 8
                        Cmd {
                            text: "Enviar archivo"; symbol: "file"; Layout.fillWidth: true
                            enabled: app.has("share")
                            onClicked: { chooser.targetId = app.device.id; chooser.open() }
                        }
                        Cmd {
                            text: "Enviar portapapeles"; symbol: "clipboard"; Layout.fillWidth: true
                            enabled: app.has("clipboard"); onClicked: app.link.send("clipboard")
                        }
                    }
                }
                Panel {
                    visible: app.connected
                    Heading { text: "Localizar" }
                    RowLayout {
                        spacing: 8
                        Cmd {
                            text: "Enviar ping"; symbol: "ping"; Layout.fillWidth: true
                            enabled: app.has("ping"); onClicked: app.link.send("ping")
                        }
                        Cmd {
                            text: "Hacer sonar"; symbol: "bell"; Layout.fillWidth: true
                            enabled: app.has("ring"); onClicked: app.link.send("ring")
                        }
                    }
                }
                Cmd {
                    visible: !!app.device.paired
                    text: "Desvincular equipo"; bare: true; fg: app.danger
                    Layout.alignment: Qt.AlignHCenter
                    onClicked: { confirm.targetId = app.device.id; confirm.open() }
                }
            }
            Panel {
                visible: app.remote && !app.has("input") && !app.stateData.error
                Note {
                    text: app.connected
                        ? "Activa la entrada remota en el equipo de destino. En Android, autoriza KDE Connect en Accesibilidad."
                        : "Elige y vincula un equipo en línea para usar el mando."
                }
            }
            GridLayout {
                visible: app.remote
                Layout.fillWidth: true
                columns: app.wide ? 2 : 1
                uniformCellWidths: true
                rowSpacing: 14
                columnSpacing: 14
                Panel {
                    RowLayout {
                        Heading { text: "Navegación" }
                        Picker {
                            id: profile
                            objectName: "profile"
                            readonly property var codes: ["auto", "android", "linux"]
                            Accessible.name: "Perfil para Inicio, Volver y desplazamiento"
                            model: ["Auto", "Android", "Linux"]
                            currentIndex: Math.max(0, codes.indexOf(app.stateData.profile))
                            Layout.fillWidth: false
                            Layout.preferredWidth: 111
                            enabled: app.has("input")
                            onActivated: index => app.link.send("profile", codes[index])
                        }
                    }
                    Rectangle {
                        Layout.alignment: Qt.AlignHCenter
                        implicitWidth: 168; implicitHeight: 168; radius: 84
                        color: app.raised
                        border.color: app.borderColor
                        enabled: app.has("input")
                        Repeater {
                            model: [["up","Arriba",0,-1], ["down","Abajo",0,1],
                                    ["left","Izquierda",-1,0], ["right","Derecha",1,0]]
                            Cmd {
                                required property var modelData
                                anchors.centerIn: parent
                                anchors.horizontalCenterOffset: modelData[2] * 60
                                anchors.verticalCenterOffset: modelData[3] * 60
                                width: 49; height: 49; roundKey: true; bare: true
                                symbol: modelData[0]; hint: modelData[1]
                                autoRepeat: true
                                onClicked: app.key(modelData[0])
                            }
                        }
                        Cmd {
                            anchors.centerIn: parent
                            text: "OK"; hint: "Aceptar"; width: 62; height: 62
                            main: true; roundKey: true
                            onClicked: app.key("enter")
                        }
                    }
                    RowLayout {
                        spacing: 8
                        enabled: app.has("input")
                        Cmd { symbol: "back"; text: "Volver"; Layout.fillWidth: true; onClicked: app.key("back") }
                        Cmd { symbol: "home"; text: "Inicio"; Layout.fillWidth: true; onClicked: app.key("home") }
                    }
                }
                Panel {
                    Heading { text: "Panel táctil"; Layout.preferredHeight: 44 }
                    Rectangle {
                        id: trackpad
                        Layout.fillWidth: true; Layout.preferredHeight: 168
                        enabled: app.has("input")
                        radius: 16; color: app.color; border.color: app.borderColor
                        clip: true
                        Grid {
                            anchors.centerIn: parent
                            columns: Math.max(1, Math.floor((trackpad.width - 16)/16))
                            spacing: 14
                            Repeater {
                                model: parent.columns * 10
                                Rectangle {
                                    width: 2; height: 2; radius: 1; color: app.subdued; opacity: 0.22
                                }
                            }
                        }
                        Column {
                            anchors.centerIn: parent
                            anchors.horizontalCenterOffset: -18
                            spacing: 6
                            visible: !touch.pressed
                            Glyph { glyph: "cursor"; tone: app.accent; side: 28; anchors.horizontalCenter: parent.horizontalCenter }
                            Copy { text: "Arrastra o toca"; color: app.subdued; font.pixelSize: 13 }
                        }
                        Rectangle {
                            width: 14; height: 14; radius: 7; color: app.accent
                            visible: touch.pressed
                            x: touch.mouseX - 7; y: touch.mouseY - 7
                        }
                        MouseArea {
                            id: touch
                            objectName: "trackpad"
                            property real px
                            property real py
                            property bool moved
                            property string targetId
                            anchors.fill: parent
                            anchors.rightMargin: 44
                            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                            preventStealing: true
                            onPressed: e => {
                                viewport.forceActiveFocus()
                                targetId = app.device.id
                                px = e.x; py = e.y; moved = false
                            }
                            onPositionChanged: e => {
                                if (!pressed || targetId !== app.device.id) return
                                let dx = e.x - px, dy = e.y - py
                                if (!moved && dx*dx + dy*dy < 16) return
                                moved = true
                                let mx = Math.round(dx*1.5), my = Math.round(dy*1.5)
                                if (mx || my) app.link.move(mx, my)
                                px = e.x; py = e.y
                            }
                            onReleased: e => {
                                if (moved || targetId !== app.device.id) return
                                app.link.send("click", e.button === Qt.RightButton ? "right"
                                    : e.button === Qt.MiddleButton ? "middle" : "left")
                            }
                            onWheel: e => {
                                if (e.angleDelta.y) app.link.send("scroll", -Math.sign(e.angleDelta.y))
                            }
                        }
                        Rectangle {
                            anchors.right: parent.right; anchors.rightMargin: 3
                            anchors.verticalCenter: parent.verticalCenter
                            width: 41; height: parent.height - 6; radius: 13
                            color: sliderArea.pressed ? app.tint : app.raised
                            Column {
                                anchors.centerIn: parent
                                spacing: 30
                                Glyph { glyph: "up"; tone: app.subdued; side: 16 }
                                Glyph { glyph: "down"; tone: app.subdued; side: 16 }
                            }
                            MouseArea {
                                id: sliderArea
                                property real py
                                property bool moved
                                property string targetId
                                anchors.fill: parent
                                preventStealing: true
                                Accessible.name: "Desplazar"
                                onPressed: e => { py = e.y; moved = false; targetId = app.device.id }
                                onPositionChanged: e => {
                                    if (!pressed || targetId !== app.device.id) return
                                    const delta = Math.trunc((e.y - py)/12)
                                    if (delta) {
                                        app.link.send("scroll", delta)
                                        py += delta*12; moved = true
                                    }
                                }
                                onReleased: e => {
                                    if (!moved && targetId === app.device.id)
                                        app.link.send("scroll", e.y < height / 2 ? -1 : 1)
                                }
                                onWheel: e => {
                                    if (e.angleDelta.y) app.link.send("scroll", -Math.sign(e.angleDelta.y))
                                }
                            }
                        }
                    }
                    RowLayout {
                        enabled: app.has("input"); spacing: 7
                        Cmd { text: "Clic"; Layout.fillWidth: true; onClicked: app.link.send("click","left") }
                        Cmd { text: app.android ? "Recientes" : "Doble"; hint: app.android ? "Aplicaciones recientes" : "Doble clic"; Layout.fillWidth: true; onClicked: app.link.send("click","double") }
                        Cmd { text: "Derecho"; hint: "Clic derecho"; Layout.fillWidth: true; onClicked: app.link.send("click","right") }
                    }
                }
                Panel {
                    Layout.fillHeight: true
                    RowLayout {
                        Layout.fillWidth: true
                        Heading {
                            text: "Multimedia"
                            visible: !players.visible
                        }
                        Glyph { glyph: "note"; visible: players.visible; tone: app.accent }
                        Picker {
                            id: players
                            visible: app.stateData.players.length > 1
                            Accessible.name: "Reproductor"
                            model: app.stateData.players
                            currentIndex: app.stateData.players.indexOf(app.stateData.player)
                            displayText: app.stateData.player || "Reproductor"
                            onActivated: index => app.link.send("player", app.stateData.players[index])
                        }
                        Copy {
                            visible: !players.visible
                            Layout.maximumWidth: 105
                            text: app.stateData.player
                            font.pixelSize: 13; color: app.accent
                        }
                    }
                    Copy {
                        Layout.fillWidth: true; Layout.minimumWidth: 0
                        color: app.subdued
                        text: [app.stateData.title,app.stateData.artist].filter(s => s).join(" · ")
                              || (app.has("media") ? "Sin título" : "Sin reproductor activo")
                    }
                    RowLayout {
                        spacing: 9
                        enabled: app.has("media")
                        Cmd { symbol: "previous"; hint: "Anterior"; Layout.fillWidth: true; onClicked: app.link.send("media","Previous") }
                        Cmd {
                            main: true
                            symbol: app.stateData.playing ? "pause" : "play"
                            hint: app.stateData.playing ? "Pausar" : "Reproducir"
                            Layout.fillWidth: true; onClicked: app.link.send("media","PlayPause")
                        }
                        Cmd { symbol: "next"; hint: "Siguiente"; Layout.fillWidth: true; onClicked: app.link.send("media","Next") }
                    }
                    RowLayout {
                        spacing: 8
                        enabled: app.has("volume")
                        Cmd {
                            symbol: app.stateData.muted ? "mute" : "speaker"
                            hint: app.stateData.muted ? "Activar sonido" : "Silenciar"
                            enabled: app.stateData.can_mute
                            onClicked: app.link.send("mute")
                        }
                        Cmd { symbol: "minus"; hint: "Bajar volumen"; autoRepeat: true; onClicked: app.link.send("volume", -5) }
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 6; radius: 3; color: app.raised
                            Rectangle {
                                width: parent.width * Math.max(0,Math.min(1,app.stateData.volume/100))
                                height: 6; radius: 3; color: app.stateData.muted ? app.subdued : app.accent
                            }
                            ToolTip {
                                visible: labelHover.hovered && !!app.stateData.volume_label
                                contentItem: Copy {
                                    text: app.stateData.volume_label
                                    width: Math.min(200, implicitWidth)
                                }
                                background: Rectangle { color: app.surface; border.color: app.borderColor; radius: 6 }
                            }
                            HoverHandler { id: labelHover }
                        }
                        Copy { text: app.stateData.volume < 0 ? "—" : app.stateData.volume + "%"; font.pixelSize: 13 }
                        Cmd { symbol: "plus"; hint: "Subir volumen"; autoRepeat: true; onClicked: app.link.send("volume", 5) }
                    }
                }
                Panel {
                    Layout.fillHeight: true
                    Heading { text: "Teclado" }
                    RowLayout {
                        enabled: app.has("input")
                        Entry {
                            id: typing
                            objectName: "typing"
                            placeholderText: "Escribe en el equipo"
                            onAccepted: if (submit.enabled) submit.click()
                            Keys.onEscapePressed: viewport.forceActiveFocus()
                        }
                        Cmd {
                            id: submit
                            symbol: "send"; hint: "Enviar texto"; main: true
                            enabled: typing.text.length > 0
                            onClicked: { app.link.send("type", typing.text); typing.clear() }
                        }
                    }
                    RowLayout {
                        enabled: app.has("input"); spacing: 6
                        Repeater {
                            model: [["Ctrl+A","select_all"],["Ctrl+C","copy"],["Ctrl+V","paste"]]
                            Cmd {
                                required property var modelData
                                Layout.fillWidth: true; Layout.preferredWidth: 66
                                text: modelData[0]; onClicked: app.key(modelData[1])
                            }
                        }
                    }
                    RowLayout {
                        enabled: app.has("input"); spacing: 7
                        Cmd { text: "Tab"; Layout.fillWidth: true; onClicked: app.key("tab") }
                        Cmd { text: "Espacio"; Layout.fillWidth: true; onClicked: app.key("space") }
                        Cmd { symbol: "delete"; hint: "Borrar"; autoRepeat: true; onClicked: app.key("delete") }
                        Cmd { text: "Intro"; Layout.fillWidth: true; onClicked: app.key("enter") }
                    }
                }
            }
        }
    }

    Repeater {
        model: [["Up","up"],["Down","down"],["Left","left"],["Right","right"],
            ["Return","enter"],["Enter","enter"],["Esc","back"],["Space","space"]]
        Item {
            id: shortcutItem
            required property var modelData
            Shortcut {
                sequence: shortcutItem.modelData[0]
                context: Qt.WindowShortcut
                enabled: app.active && app.remote && app.has("input") && !typing.activeFocus
                    && !destination.activeFocus && !destination.popup.visible
                    && !profile.activeFocus && !profile.popup.visible
                    && !players.activeFocus && !players.popup.visible && !confirm.visible && !chooser.visible
                onActivated: app.key(shortcutItem.modelData[1])
            }
        }
    }
    FileDialog {
        id: chooser
        objectName: "shareDialog"
        property string targetId
        title: "Enviar archivo"
        onAccepted: {
            if (app.has("share") && targetId === app.device.id) app.link.file(selectedFile)
            else app.toast("El equipo cambió. Selecciona de nuevo el archivo.")
        }
    }
    Popup {
        id: confirm
        objectName: "forgetDialog"
        property string targetId
        modal: true
        focus: true
        width: Math.min(400, app.width - 30)
        anchors.centerIn: Overlay.overlay
        padding: 20
        background: Rectangle { radius: 18; color: app.surface; border.color: app.borderColor }
        contentItem: ColumnLayout {
            spacing: 16
            Note { text: "¿Desvincular " + ((app.device.name || "").slice(0, 110)) + "? Tendrás que volver a vincularlo para conectarte."; color: app.ink }
            RowLayout {
                Cmd { text: "Cancelar"; Layout.fillWidth: true; onClicked: confirm.close() }
                Cmd {
                    text: "Desvincular"; Layout.fillWidth: true; fg: app.danger
                    enabled: confirm.targetId === app.device.id
                    onClicked: {
                        if (confirm.targetId === app.device.id && app.device.paired)
                            app.link.send("unpair")
                        confirm.close()
                    }
                }
            }
        }
    }
    function toast(message) {
        feedback.text = message
        hideToast.restart()
    }
    Connections {
        target: app.link
        function onNotice(message) { app.toast(message) }
    }
    Timer { id: hideToast; interval: 3600 }
    Rectangle {
        z: 10
        visible: hideToast.running
        anchors.bottom: parent.bottom; anchors.bottomMargin: 16
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(app.width - 22, feedback.implicitWidth + 30)
        height: feedback.implicitHeight + 18
        color: app.ink; radius: 12
        Note { id: feedback; anchors.centerIn: parent; width: parent.width - 30; color: app.surface }
    }
}
