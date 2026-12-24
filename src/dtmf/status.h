// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDebug>

// Record transitions, never digits, numbers, D-Bus paths, or raw errors.
// A successful reply only confirms the modem-side transaction.
inline const char *dtmfStatus(const QDBusPendingReply<> &reply)
{
    if (!reply.isError())
        return "accepted";
    const auto error = reply.error();
    const auto name = error.name();
    if (name.endsWith(QStringLiteral(".WrongState")))
        return "inactive";
    if (name.endsWith(QStringLiteral(".Unsupported")))
        return "unsupported";
    if (name.endsWith(QStringLiteral(".Unauthorized")) || error.type() == QDBusError::AccessDenied)
        return "denied";
    if (error.type() == QDBusError::NoReply || error.type() == QDBusError::Timeout)
        return "timeout";
    if (name.contains(QStringLiteral(".Qmi."), Qt::CaseInsensitive))
        return "qmi-error";
    return "failed";
}

inline void dtmfReport(const char *status)
{
    static QByteArray last;
    if (last != status) {
        last = status;
        qInfo().noquote() << "XperiaKeypad" << last;
    }
}

inline void observeDtmf(QObject *owner, const QDBusPendingReply<> &reply)
{
    if (reply.isFinished()) {
        dtmfReport(dtmfStatus(reply));
        return;
    }
    auto watcher = new QDBusPendingCallWatcher(reply, owner);
    QObject::connect(watcher, &QDBusPendingCallWatcher::finished, owner,
                     [](QDBusPendingCallWatcher *done) {
        dtmfReport(dtmfStatus(QDBusPendingReply<>(*done)));
        done->deleteLater();
    });
}
