/*
 *   SPDX-FileCopyrightText: 2014 Aaron Seigo <aseigo@kde.org>
 *   SPDX-FileCopyrightText: 2014 Marco Martin <mart@kde.org>
 *
 *   SPDX-License-Identifier: LGPL-2.0-or-later
 */

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami


GridLayout {
    id: pad

    required property var editor
    property bool callActive: false
    property bool canDial: false
    readonly property bool showBottomRow: !callActive
    signal confirmDial()
    signal digit(string tone)
    function onPadNumberPressed(number) {
        if (callActive) digit(number)
        else editor.insert(editor.cursorPosition,number)
    }
    function erase() {
        editor.remove(Math.max(0,editor.cursorPosition-1),editor.cursorPosition)
    }

    columns: 3
    rowSpacing: 10
    columnSpacing: 10
    Keys.onPressed: (event) => {
        if (!callActive && event.key === Qt.Key_Backspace)
            pad.erase();
        else if ((event.key === Qt.Key_Enter || event.key === Qt.Key_Return) && pad.showBottomRow && pad.canDial)
            pad.confirmDial();
        else if (["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "#", "+"].includes(event.text))
            onPadNumberPressed(event.text);
    }

    DialerButton {
        id: one

        text: "1"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "2"
        sub: "ABC"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "3"
        sub: "DEF"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "4"
        sub: "GHI"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "5"
        sub: "JKL"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "6"
        sub: "MNO"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "7"
        sub: "PQRS"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "8"
        sub: "TUV"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "9"
        sub: "WXYZ"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        display: "＊"
        text: "*"
        special: true
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
        onHeld: (text) => {
            return onPadNumberPressed(text);
        }
    }

    DialerButton {
        text: "0"
        subdisplay: "＋"
        sub: "+"
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
        onHeld: onPadNumberPressed("+")
    }

    DialerButton {
        display: "＃"
        text: "#"
        special: true
        onClicked: (text) => {
            return onPadNumberPressed(text);
        }
        onHeld: (text) => {
            return onPadNumberPressed(text);
        }
    }

    Item {
        visible: pad.showBottomRow
        Layout.fillWidth: true
        Layout.fillHeight: true
    }

    // call button
    Controls.AbstractButton {
        id: callButton

        visible: pad.showBottomRow
        Layout.fillWidth: true
        Layout.fillHeight: true
        enabled: pad.showBottomRow && pad.canDial
        opacity: enabled ? 1 : 0.8
        onClicked: pad.confirmDial()

        background: Rectangle {
            anchors.centerIn: parent
            height: parent.height
            width: height
            radius: height / 2
            color: Kirigami.Theme.highlightColor
            opacity: callButton.pressed ? 0.7 : 1

            Kirigami.Icon {
                source: "call-start"
                anchors.fill: parent
                anchors.margins: pad.height < 380 ? Kirigami.Units.smallSpacing : Kirigami.Units.largeSpacing
                color: "white"
                isMask: true
            }

        }

    }

    DialerIconButton {
        id: delButton

        visible: pad.showBottomRow
        Layout.fillWidth: true
        Layout.fillHeight: true
        enabled: pad.showBottomRow && pad.editor.text.length > 0
        opacity: enabled ? 1 : 0.5
        source: "edit-clear"
        size: Kirigami.Units.gridUnit * 2
        onPressed: {
            pad.erase();
        }
        onPressAndHold: {
            editor.clear();
        }
    }

}
