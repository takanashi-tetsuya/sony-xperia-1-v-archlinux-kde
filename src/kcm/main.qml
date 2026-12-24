import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import org.kde.kcmutils as KCM
import org.kde.kirigami as K
KCM.SimpleKCM {
    id: root
    readonly property var net: kcm.network
    readonly property bool zh: Qt.locale().name.startsWith("zh")
    title: zh ? "行動網路" : "Cellular Network"
    ColumnLayout {
        spacing: K.Units.largeSpacing
        K.Heading {
            text: net.Ready ? "SIM " + net.SimSlot + "    " + String(net.Technology).toUpperCase() : (zh ? "等待數據機" : "Waiting for modem")
            level: 1
        }
        C.Label {
            visible: !!net.Ready
            text: net.Roaming ? (zh ? "漫遊中" : "Roaming") : net.Home ? (zh ? "已連接本網" : "Home network") : String(net.State)
        }
        C.ProgressBar {
            Layout.fillWidth: true
            visible: !!net.Attached
            from: 0; to: 100
            value: Number(net.Signal || 0)
        }
        C.Label {
            visible: !!net.Attached
            text: (zh ? "訊號強度　" : "Signal strength   ") + Number(net.Signal || 0) + "%"
        }
        K.Separator { Layout.fillWidth: true }
        C.SwitchDelegate {
            Layout.fillWidth: true
            text: zh ? "行動數據" : "Mobile data"
            enabled: !!net.Ready && (!!net.Enabled || !!net.Home)
            checked: !!net.Enabled
            checkable: false
            onClicked: kcm.setData(!net.Enabled)
        }
        C.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: net.Error ? (zh ? "切換失敗" : "Change failed") : (zh ? "僅限 SIM 1 在本網時啟用。使用數據可能產生費用。" : "Available on SIM 1 on your home network. Data charges may apply.")
        }
    }
}
