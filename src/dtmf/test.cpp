// SPDX-License-Identifier: GPL-2.0-or-later
#include "status.h"
#include <QCoreApplication>
#include <QDBusMessage>
#include <cassert>
int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    auto call = QDBusMessage::createMethodCall("org.example.Mock", "/test", "org.example.Test", "Probe");
    auto ok = QDBusPendingCall::fromCompletedCall(call.createReply());
    assert(QByteArray(dtmfStatus(ok)) == "accepted");
    observeDtmf(&app, ok);
    observeDtmf(&app, ok);
    for (const auto &[name, label] : QList<QPair<QString, QByteArray>>{
             {"org.example.WrongState", "inactive"}, {"org.example.Unsupported","unsupported"},
             {"org.example.Unauthorized","denied"},{"org.example.Qmi.Protocol","qmi-error"},
             {"org.freedesktop.DBus.Error.NoReply","timeout"}, {"org.example.Other","failed"}}) {
        auto bad = QDBusPendingCall::fromError(QDBusError(call.createErrorReply(name, "PRIVATE_TEST_MESSAGE")));
        assert(QByteArray(dtmfStatus(bad)) == label);
        observeDtmf(&app, bad);
    }
}
