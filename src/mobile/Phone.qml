import QtQuick
import "dialpad" as PlasmaDialer
import QtQuick.Controls as C
import QtQuick.Layouts
import org.kde.kirigami as K

C.ApplicationWindow {
    id: root
    width:411; height:920; visible:true
    title: messagesMode ? "Xperia 簡訊" : "Xperia 電話"
    function tel(text) {
        if (!messagesMode && !review.opened && !root.waiting && backend.valid(text)) {
            dial.text=text
            dial.cursorPosition=dial.length
        }
    }
    property bool writing: false
    property bool waiting: false
    property var liveCalls: []
    property var inbox: []
    property var history: []
    property string routeState: "idle"
    property int callLevel: 2
    property bool muted: false
    property bool tones: false
    property var connected: liveCalls.filter(c=>c.phase==="active")
    property string info: "正在讀取 SIM 狀態…"
    property string feedback: ""
    function compose(peer) {
        destination.text=peer
        writing=true
        backend.select(peer)
    }
    function goBack() {
        if (writing && draft.length===0) { writing=false; backend.select("") }
        else if (writing) discard.open()
        else close()
    }
    function confirm(kind,peer,body) {
        if (waiting || !backend.valid(peer)) return
        review.action=kind;review.peer=peer;review.body=body;review.open()
    }
    Timer {
        id: openPanel
        interval: 250
        property var editor
        function show(field) { editor=field;restart() }
        onTriggered: if (root.active && editor && editor.activeFocus) backend.keyboard()
    }
    Shortcut { sequences:["Back","Escape"]; onActivated:root.goBack() }
    Connections {
        target:backend
        function onStatus(text) {root.info=text}
        function onNotice(text) {root.feedback=text}
        function onCalls(rows) {
            root.liveCalls=rows
            if (!rows.length) root.tones=false
        }
        function onAudio(state,level,mute) {
            root.routeState=state;root.callLevel=level;root.muted=mute
        }
        function onThreads(rows) {root.inbox=rows}
        function onMessages(rows) {root.history=rows; Qt.callLater(function(){thread.positionViewAtEnd()})}
        function onFinished(kind,ok) {
            root.waiting=false
            root.feedback=ok?(kind==="dial"?"已交給數據機撥號":"簡訊已排入傳送"):"請求未確認，請先檢查狀態再重試"
            if(ok && kind==="sms") {draft.clear();backend.select(destination.text)}
        }
    }
    C.Dialog {
        id:review; anchors.centerIn:parent; modal:true; width:parent.width-30
        property string action;property string peer;property string body
        title: action==="sms"?"傳送簡訊？":"撥出電話？"
        standardButtons:C.Dialog.Ok|C.Dialog.Cancel
        contentItem:C.Label {
            text:review.peer+"\n"+(review.body?review.body+"\n":"")+"可能產生電信費用"
            wrapMode:Text.WrapAnywhere; textFormat:Text.PlainText;maximumLineCount:8;elide:Text.ElideRight
        }
        onAccepted: {root.waiting=true;backend.confirm(action,peer,body)}
    }
    C.Dialog {
        id:discard;width:Math.min(350,root.width-32);anchors.centerIn:parent;modal:true; title:"捨棄未傳送的草稿？"
        standardButtons:C.Dialog.Discard|C.Dialog.Cancel
        onDiscarded:{draft.clear();root.writing=false;backend.select("");close()}
    }
    header:C.ToolBar {
        RowLayout {
            anchors.fill:parent
            C.ToolButton {text:root.writing?"返回":"關閉";Layout.preferredHeight:48;onClicked:root.goBack();enabled:!root.waiting}
            K.Heading {level:2;text:root.title;Layout.fillWidth:true}
            C.ToolButton {visible:messagesMode&&!root.writing;text:"新增";Layout.preferredHeight:48;onClicked:root.compose("")}
        }
    }
    ColumnLayout {
        anchors.fill:parent;anchors.margins:14;spacing:9
        C.Label {Layout.fillWidth:true;text:root.info;horizontalAlignment:Text.AlignHCenter;font.pixelSize:13;elide:Text.ElideRight}
        C.Label {Layout.fillWidth:true; text:root.feedback;visible:text!=="";wrapMode:Text.Wrap}
        Repeater {
            model:messagesMode?[]:root.liveCalls
            delegate:RowLayout {
                required property var modelData
                Layout.fillWidth:true
                C.Label {text:modelData.peer+" · "+({"incoming":"來電","active":"通話中","dialing":"撥號中","alerting":"響鈴中","waiting":"等待","held":"保留","ending":"結束中"})[modelData.phase];Layout.fillWidth:true;elide:Text.ElideRight;textFormat:Text.PlainText}
                C.Button {text:"接聽"; visible:["incoming","waiting"].includes(modelData.phase);onClicked:backend.control(modelData.cid,"Answer")}
                C.Button {text:"掛斷";onClicked:backend.control(modelData.cid,"Hangup")}
            }
        }
        ColumnLayout {
            visible:!messagesMode && root.liveCalls.length>0
            Layout.fillWidth:true;Layout.fillHeight:true
            C.Label {Layout.alignment:Qt.AlignHCenter
                text:({"idle":"等待接通","starting":"正在連接音訊","active":"聽筒 · 音量 "+(root.callLevel+1)+"/8","error":"通話音訊無法使用"})[root.routeState]}
            RowLayout {
                Layout.alignment:Qt.AlignHCenter
                enabled:root.routeState==="active"
                C.Button {text:"−";enabled:root.callLevel>0;onClicked:backend.setAudio(root.callLevel-1,root.muted)}
                C.Button {text:root.muted?"取消靜音":"麥克風靜音";onClicked:backend.setAudio(root.callLevel,!root.muted)}
                C.Button {text:"＋";enabled:root.callLevel<7;onClicked:backend.setAudio(root.callLevel+1,root.muted)}
            }
            C.Button {text:root.tones?"收起鍵盤":"撥號鍵盤";Layout.alignment:Qt.AlignHCenter;enabled:root.connected.length===1;onClicked:root.tones=!root.tones}
            PlasmaDialer.Dialpad {
                visible:root.tones && root.connected.length===1
                Layout.fillHeight:true;Layout.fillWidth:true;Layout.maximumHeight:360
                editor:dial;callActive:true
                onDigit:(tone)=>{if (root.connected.length===1) backend.dtmf(root.connected[0].cid,tone)}
            }
            Item {Layout.fillHeight:true;visible:!root.tones}
        }
        ColumnLayout {
            Layout.fillWidth:true;Layout.fillHeight:true;visible:!messagesMode && !root.liveCalls.length
            Item {Layout.fillHeight:true;Layout.maximumHeight:110}
            C.Label {text:"測試版 · 僅驗證內建聽筒和麥克風"; Layout.alignment:Qt.AlignHCenter;opacity:.72}
            RowLayout {
                C.TextField {id:dial; onPressed: openPanel.show(dial);objectName:"dial"; Layout.fillWidth:true; font.pixelSize:26;horizontalAlignment:Text.AlignHCenter
                    inputMethodHints:Qt.ImhDialableCharactersOnly;maximumLength:22;placeholderText:"電話號碼"}
                C.ToolButton {text:"⌫";font.pixelSize:22;onClicked:dial.remove(Math.max(0,dial.length-1),dial.length);onPressAndHold:dial.clear()}
            }
            PlasmaDialer.Dialpad {
                Layout.fillHeight:true; Layout.fillWidth:true; Layout.maximumHeight:440
                Layout.alignment:Qt.AlignHCenter
                editor:dial
                canDial:!root.waiting && backend!==null && backend.valid(dial.text)
                onConfirmDial:root.confirm("dial",dial.text,"")
            }
        }
        ListView {
            visible:messagesMode&&!root.writing;Layout.fillWidth:true;Layout.fillHeight:true;clip:true
            id:inboxList;model:root.inbox
            ColumnLayout {
                anchors.centerIn:parent;visible:inboxList.count===0; spacing:12
                K.Heading {text:"沒有對話";level:2;Layout.alignment:Qt.AlignHCenter}
                C.Button {text:"撰寫簡訊";highlighted:true;Layout.alignment:Qt.AlignHCenter;onClicked:root.compose("")}
            }
            delegate:C.ItemDelegate {
                required property var modelData
                width:ListView.view.width
                contentItem:ColumnLayout {
                    RowLayout {
                        C.Label {text:modelData.peer;textFormat:Text.PlainText;elide:Text.ElideRight;font.bold:modelData.unread>0;Layout.fillWidth:true}
                        C.Label {text:modelData.when;opacity:.7}
                    }
                    C.Label {text:modelData.summary;textFormat:Text.PlainText;Layout.fillWidth:true;elide:Text.ElideRight;maximumLineCount:1;opacity:.8}
                }
                onClicked:root.compose(modelData.peer)
            }
        }
        ColumnLayout {
            visible:messagesMode&&root.writing;Layout.fillWidth:true;Layout.fillHeight:true
            C.TextField {id:destination; onPressed: openPanel.show(destination); Layout.fillWidth:true; inputMethodHints:Qt.ImhDialableCharactersOnly
                placeholderText:"收件人號碼"; enabled:!root.waiting; onEditingFinished:backend.select(text)}
            ListView {
                id:thread;Layout.fillWidth:true;Layout.fillHeight:true;clip:true;model:root.history;spacing:12
                delegate:ColumnLayout {
                    required property var modelData
                    width:ListView.view.width
                    C.Label {text:modelData.body;textFormat:Text.PlainText;Layout.fillWidth:true;wrapMode:Text.WrapAnywhere;horizontalAlignment:modelData.outgoing?Text.AlignRight:Text.AlignLeft}
                    C.Label {text:modelData.when+(modelData.outgoing?" · "+modelData.state:"");opacity:.7;Layout.fillWidth:true;horizontalAlignment:modelData.outgoing?Text.AlignRight:Text.AlignLeft}
                }
            }
            RowLayout {
                C.ScrollView {Layout.fillWidth:true;Layout.preferredHeight:96
                    C.TextArea {id:draft; onPressed: openPanel.show(draft);enabled:!root.waiting;wrapMode:Text.Wrap;placeholderText:"輸入簡訊";textFormat:TextEdit.PlainText}
                }
                C.Button {text:"送出";Layout.preferredHeight:50;enabled:!root.waiting&&backend!==null&&backend.valid(destination.text)&&draft.text.trim().length>0
                    onClicked:root.confirm("sms",destination.text,draft.text)}
            }
        }
    }
}
