// SPDX-License-Identifier: MIT
// Exercise the actual KDE widget on the host with synthetic values only.
#define DIALOG_FIXTURE
#include "kde-enroll-auth.cpp"
#include <cassert>
#include <cstdio>
static void trial(int mode,bool sync=false,int cancel=0)
{
    int pair[2];
    assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
    int prompts=0;
    QTimer tick;
    QObject::connect(&tick,&QTimer::timeout,[&](){
        auto *prompt=qobject_cast<KPasswordDialog*>(QApplication::activeModalWidget());
        if(!prompt)return;
        prompts++;
        if(cancel==prompts){prompt->reject();return;}
        if(sync && prompts==1){
            auto *box=prompt->buttonBox()->findChild<QCheckBox*>();
            assert(box);
            box->setChecked(true);
        }
        prompt->setPassword(prompts==1?QStringLiteral("fixture"):QStringLiteral("old"));
        prompt->accept();
    });
    tick.start(8);
    assert(submit(pair[0],mode)==!cancel);
    tick.stop();
    close(pair[0]);
    bool two=mode==LEGACY || sync;
    assert(prompts==(cancel?cancel:two?2:1));
    input_lengths h{};
    if(cancel)assert(recv(pair[1],&h,sizeof h,0)==0);
    else{
        assert(recv(pair[1],&h,sizeof h,0)==sizeof h);
        assert(h.current==7 && h.previous==(two?3:0));
        char data[12]={};
        assert(recv(pair[1],data,sizeof data,0)==(two?10:7));
        assert(!strcmp(data,two?"fixtureold":"fixture"));
    }
    close(pair[1]);
}
int main(int argc,char **argv)
{
    QApplication app(argc,argv);
    app.setQuitOnLastWindowClosed(false);
    trial(FRESH);trial(LINKED);trial(LEGACY);trial(LINKED,true);
    trial(LEGACY,false,1);trial(LEGACY,false,2);trial(LINKED,true,2);
    puts("Native KDE dialog: create, existing, migration, explicit resync and cancellations passed");
}
