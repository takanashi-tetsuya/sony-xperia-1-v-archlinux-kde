// SPDX-License-Identifier: MIT
// Only a KDE authorization prompt. The stock Users KCM owns enrollment.
#include "dialog-wire.h"
#include <KPasswordDialog>
#include <QApplication>
#include <QCheckBox>
#include <QLineEdit>
#include <QPushButton>
#include <QTimer>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <unistd.h>
#include <cstring>

static bool ask(QByteArray &secret, const QString &message, bool *changed=nullptr)
{
    KPasswordDialog dialog;
    dialog.setWindowTitle(QStringLiteral("KDE · 指紋錄入授權"));
    dialog.setPrompt(message);
    dialog.setRevealPasswordMode(KPassword::RevealMode::Never);
    QCheckBox *sync=nullptr;
    if (changed) {
        sync=new QCheckBox(QStringLiteral("我已更改帳號密碼，需要同步"),&dialog);
        dialog.buttonBox()->addButton(sync, QDialogButtonBox::ActionRole);
    }
    for (auto *field:dialog.findChildren<QLineEdit *>())
        field->setInputMethodHints(Qt::ImhNoPredictiveText | Qt::ImhSensitiveData | Qt::ImhNoAutoUppercase);
    if (dialog.exec()!=QDialog::Accepted) return false;
    if (changed) *changed=sync->isChecked();
    secret=dialog.password().toUtf8();
    dialog.setPassword(QString());
    return !secret.isEmpty() && secret.size()<=INPUT_MAX && !secret.contains('\0');
}

static bool submit(int fd,int mode)
{
    QByteArray current,previous;
    bool changed=false;
    bool ok=ask(current,mode==FRESH ? QStringLiteral("輸入目前的 KDE 密碼或 PIN，建立裝置憑證並授權新增指紋。")
                                    : QStringLiteral("輸入目前的 KDE 密碼或 PIN，授權新增指紋。"),
                mode==LINKED ? &changed : nullptr);
    if (ok && (mode==LEGACY || changed))
        ok=ask(previous,mode==LEGACY ? QStringLiteral("輸入舊硬體 PIN，將指紋憑證同步為目前的 KDE 密碼。")
                                     : QStringLiteral("輸入變更前的 KDE 密碼，同步指紋憑證。"));
    if (ok) {
        input_lengths h{uint16_t(current.size()),uint16_t(previous.size())};
        struct iovec fields[]={{&h,sizeof h},{current.data(),size_t(current.size())},
                               {previous.data(),size_t(previous.size())}};
        struct msghdr msg{};
        msg.msg_iov=fields;
        msg.msg_iovlen=3;
        ok=sendmsg(fd,&msg,MSG_NOSIGNAL)==ssize_t(sizeof h+h.current+h.previous);
    }
    explicit_bzero(current.data(),current.size());
    explicit_bzero(previous.data(),previous.size());
    return ok;
}

#ifndef DIALOG_FIXTURE
int main(int argc,char **argv)
{
    struct ucred peer{};
    socklen_t len=sizeof peer;
    uint8_t mode=0;
    if (!getuid() || getuid()!=geteuid() || prctl(PR_SET_DUMPABLE,0) ||
        getsockopt(0,SOL_SOCKET,SO_PEERCRED,&peer,&len) || len!=sizeof peer ||
        peer.uid || peer.pid!=getppid() || recv(0,&mode,1,0)!=1 ||
        mode<FRESH || mode>LINKED) return 1;
    QApplication app(argc,argv);
    app.setQuitOnLastWindowClosed(false);
    QTimer::singleShot(68000,&app,&QApplication::quit);
    return submit(0,mode)?0:1;
}
#endif
