#!/usr/bin/python3
"""Show dmail on Plasma without taking the radio away from its owner."""
import sys
import dbus
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QPushButton

app = QApplication(sys.argv)
app.setDesktopFileName('org.xperia.MobileData')
win = QWidget()
win.setWindowTitle('Xperia · 行動網路')
layout = QVBoxLayout(win)
layout.setContentsMargins(20, 28, 20, 20)
layout.setSpacing(18)
title = QLabel('行動網路')
title.setStyleSheet("font-size: 25px; font-weight: bold;")
layout.addWidget(title)
label = QLabel()
label.setStyleSheet("font-size: 16px; padding: 16px; border-radius: 14px; background-color: palette(base);")
label.setWordWrap(True)
layout.addWidget(label)
switch = QPushButton()
switch.setMinimumHeight(58)
layout.addWidget(switch)
info = QLabel('使用行動數據可能產生費用。只允許在 SIM1 已連上本網時啟用。')
info.setWordWrap(True)
layout.addWidget(info)
layout.addStretch()
close = QPushButton('返回桌面')
close.setMinimumHeight(48)
close.clicked.connect(win.close)
layout.addWidget(close)
bus = dbus.SystemBus()
def read():
    obj = bus.get_object('org.dmail', '/org/dmail', introspect=False)
    get = dbus.Interface(obj, 'org.freedesktop.DBus.Properties').Get
    on = bool(get('org.dmail.Data1', 'Enabled', timeout=1))
    def modem(key):
        return get('org.dmail.Modem1', key, timeout=1)
    home = modem('SimSlot') == 1 and modem('Attached') and not modem('Roaming')
    return obj, on, home, str(modem('Technology')), str(get('org.dmail.Data1', 'State', timeout=1))

def update():
    try:
        _, on, home, tech, state = read()
        status = {'off':'已關閉','connected':'已連線','connecting':'連線中','disconnected':'未連線','on':'已啟用'}.get(state,state)
        label.setText(f"SIM 1　　{tech.upper() if home else '未註冊本網'}\n\n行動數據　{status}")
        switch.setText('停用行動數據' if on else '啟用行動數據')
        switch.setEnabled(bool(home or on))
    except dbus.DBusException:
        label.setText('等待數據機服務')
        switch.setText('行動數據')
        switch.setEnabled(False)

def toggle():
    try:
        obj, on, home, _, _ = read()
        if on or home:
            dbus.Interface(obj, 'org.dmail.Data1').SetEnabled(dbus.Boolean(not on), timeout=4)
    except dbus.DBusException:
        info.setText('切換失敗，請檢查 SIM 和本網註冊狀態。')
    update()

switch.clicked.connect(toggle)
timer = QTimer(win)
timer.timeout.connect(update)
timer.start(3000)
update()
win.show()
sys.exit(app.exec())
