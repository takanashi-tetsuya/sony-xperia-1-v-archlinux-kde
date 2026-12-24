// SPDX-License-Identifier: MIT
#include <KQuickConfigModule>
#include <KPluginFactory>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QTimer>

class XperiaCellular : public KQuickConfigModule {
    Q_OBJECT
    Q_PROPERTY(QVariantMap network READ network NOTIFY changed)
    QVariantMap values;
    bool pending = false;
    QTimer timer;
    QDBusMessage method(QString iface, QString op) const {
        return QDBusMessage::createMethodCall("org.dmail","/org/dmail",iface,op);
    }
    void read(const QString &group, QVariantMap next, int request) {
        auto call=method("org.freedesktop.DBus.Properties","GetAll");
        call << "org.dmail."+group+"1";
        auto watcher=new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call,1200),this);
        connect(watcher,&QDBusPendingCallWatcher::finished,this,[this,next,group,request](auto *w)mutable{
            QDBusPendingReply<QVariantMap> result=*w;
            w->deleteLater();
            if(result.isError()){pending=false;values.clear();emit changed();return;}
            const auto properties=result.value();
            if(group=="Modem"){
                for (const auto k:{"Signal","State","Attached","SimSlot","Technology","Roaming"})
                    if(properties.contains(k)) next[k]=properties.value(k);
                read("Data",next,request);return;
            }
            next["Enabled"]=properties.value("Enabled");
            next["DataState"]=properties.value("State");
            next["Ready"]=next["Enabled"].isValid() && next["Attached"].isValid();
            next["Home"]=next["SimSlot"].toUInt()==1 && next["Attached"].toBool()
                         && next.contains("Roaming") && !next["Roaming"].toBool();
            values=next;
            pending=false;
            emit changed();
            if(request<0 || !next["Ready"].toBool() || (request && !next["Home"].toBool())
               || bool(request)==next["Enabled"].toBool())return;
            auto set=method("org.dmail.Data1","SetEnabled");
            set << bool(request);
            pending=true;
            auto update=new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(set,5000),this);
            connect(update,&QDBusPendingCallWatcher::finished,this,[this](auto *done){
                bool error=done->isError();done->deleteLater();pending=false;
                if(error){values["Error"]=true;emit changed();}
                else refresh();
            });
        });
    }
    void refresh(){ if(!pending){pending=true;read("Modem",{},-1);} }
public:
    XperiaCellular(QObject *parent,const KPluginMetaData &md):KQuickConfigModule(parent,md){
        setButtons(NoAdditionalButton);
        connect(&timer,&QTimer::timeout,this,&XperiaCellular::refresh);
        timer.start(4000);refresh();
    }
    QVariantMap network() const {return values;}
    Q_INVOKABLE void setData(bool on){
        if(!pending){pending=true;read("Modem",{},on?1:0);}
    }
signals:
    void changed();
};
K_PLUGIN_CLASS_WITH_JSON(XperiaCellular, "network.json")
#include "cellular.moc"
