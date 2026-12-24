import QtQuick
import QtQuick.Controls as C
import QtQuick.Layouts
import org.kde.kirigami as K
import Xperia 1.0

C.ApplicationWindow {
    id: root
    objectName: "XperiaCamera"
    width: 411; height: 920; visible: true; title: "Xperia Camera"
    color: "#090b0f"
    property int lens: 1
    property bool ready: false
    property bool busy: false
    property bool hasPhoto: false
    property string status: ""
    Connections {
        target: backend
        function onState(text, ok, working) { root.status=text; root.ready=ok; root.busy=working }
        function onSaved() { root.hasPhoto=true }
    }
    onClosing: function(event) { if (root.busy) event.accepted=false }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.margins: 8
            C.ToolButton { text:"關閉";palette.buttonText:"white";palette.windowText:"white";Layout.preferredHeight:44; icon.color: "white"; enabled: !root.busy; onClicked: root.close() }
            Text { text: "XPERIA"; font.letterSpacing: 3; font.bold: true; color: "white"; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
            C.ToolButton { text:"重試";palette.buttonText:"white";palette.windowText:"white";Layout.preferredHeight:44; icon.color: "white"; enabled: !root.busy; onClicked: backend.lens(root.lens) }
        }
        Item {
            Layout.fillWidth:true; Layout.fillHeight:true
            Preview { objectName: "preview"; anchors.fill:parent }
            MouseArea {
                anchors.fill:parent; enabled:root.ready
                onClicked: function(mouse) {
                    if (backend.focus(mouse.x,mouse.y)) {
                        mark.x=mouse.x-24; mark.y=mouse.y-24
                        mark.visible=true; hideMark.restart()
                    }
                }
            }
            Rectangle { id:mark; width:48;height:48;radius:6; color:"transparent";border.color:"#ffcb68";border.width:2;visible:false
                Timer {id:hideMark;interval:1400;onTriggered:mark.visible=false} }
            Rectangle {
                anchors.bottom:parent.bottom;anchors.horizontalCenter:parent.horizontalCenter
                width:Math.min(parent.width,statusText.implicitWidth+30);height:36;radius:18;color:"#ba101318";visible:root.status.length>0
                Text {id:statusText;anchors.centerIn:parent;text:root.status;color:"white"}
            }
        }
        RowLayout {
            Layout.fillWidth:true;Layout.margins:8;spacing:4
            Repeater {
                model:["0.67×","1×","3.54×","5.21×","前置"]
                delegate: C.AbstractButton {
                    required property int index
                    required property string modelData
                    Layout.preferredWidth:64;Layout.fillWidth:true;Layout.preferredHeight:44
                    enabled: !root.busy
                    background: Rectangle {radius:22; color:parent.down?"#637286":(root.lens===parent.index?"#f5c26b":"#272b32")}
                    contentItem: Text {text:parent.modelData; font.bold:true;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter;color:root.lens===parent.index?"#161719":"white"}
                    onClicked: {root.lens=index;mark.visible=false;backend.lens(index)}
                }
            }
        }
        RowLayout {
            Layout.fillWidth:true; Layout.leftMargin:20; Layout.rightMargin:20; Layout.bottomMargin:10
            C.ToolButton { text:"照片"; palette.buttonText:"white"; palette.windowText:"white"; Layout.preferredWidth:68; Layout.preferredHeight:44;icon.color:"white";enabled:root.hasPhoto&&!root.busy;onClicked:backend.review() }
            Item {Layout.fillWidth:true}
            C.AbstractButton {
                id:shot; objectName:"shutter"; Accessible.name: "拍照"
                enabled:root.ready; Layout.preferredHeight:70;Layout.preferredWidth:70
                background:Rectangle {radius:35; color:"transparent"; border.color:shot.enabled?"white":"#70747a";border.width:3
                    Rectangle {anchors.fill:parent;anchors.margins:7;radius:28;color:shot.down?"#f5c26b":(shot.enabled?"white":"#40434c")} }
                onClicked:backend.photo()
            }
            Item {Layout.fillWidth:true}
            C.ToolButton { text:"翻轉"; palette.buttonText:"white"; palette.windowText:"white"; Layout.preferredWidth:68; Layout.preferredHeight:44;icon.color:"white";enabled:!root.busy;onClicked:{root.lens=root.lens===4?1:4;backend.lens(root.lens)} }
        }
    }
}
