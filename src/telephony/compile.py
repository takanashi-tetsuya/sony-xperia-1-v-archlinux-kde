from pathlib import Path as P
import os, subprocess as sp, re, shlex
S=P('../plasma-dialer').resolve()
U=P('root/usr').resolve()
out=P('obj').resolve()
os.chdir(out)
cross=P(os.environ['D'])/'candidate/fingerprint/cross/usr'
qt=P('/usr/lib/qt6')
src=[S/(n+'/src') for n in ('modem-daemon','kde-telephony-daemon','kde-telephony-plugin-declarative','plasma-dialer')]
mapper=S/'kde-telephony-daemon/contactphonenumbermapper'
meta=S/'kde-telephony-meta/meta-types/include'
xml=S/'kde-telephony-meta/dbus-xmls/manual'
inc=U/'include'
includes=[out,mapper,meta,*src,inc/'qt6',*sorted((inc/'qt6').glob('Qt*')),*sorted((inc/'KF6').glob('*')),inc/'libcallaudio-0.1',inc/'glib-2.0',U/'lib/glib-2.0/include',inc/'libmm-glib',inc/'ModemManager',inc/'libqmi-glib',inc]
defs=['-DMODEM_SUBSYSTEM_MM','-DQT_NO_DEBUG','-DQT_NO_KEYWORDS','-DTRANSLATION_DOMAIN="plasma-dialer"']
flags=defs+['-I'+str(p) for p in includes if p.is_dir()]
cpp=[cross/'bin/aarch64-linux-gnu-g++-15','-B/usr/aarch64-linux-gnu/lib/','-B/usr/aarch64-linux-gnu/bin/','-B/usr/lib/gcc-cross/aarch64-linux-gnu/15/', '-isystem',cross/'aarch64-linux-gnu/include/c++/15','-isystem',cross/'aarch64-linux-gnu/include/c++/15/aarch64-linux-gnu','-isystem','/usr/aarch64-linux-gnu/include']
flags.remove('-I'+str(inc))
flags+=['-idirafter',str(inc)]
def quote(lst):return shlex.join([str(p) for p in lst])
def run(*args):sp.run(args,check=True)
def write(p,s):
 p=P(p)
 if not p.exists() or p.read_text()!=s:p.write_text(s)
write('version.h','#define PLASMADIALER_VERSION_STRING "6.8.4"\n')
run('/usr/lib/libexec/kf6/kconfig_compiler_kf6',src[3]/'config.kcfg',src[3]/'config.kcfgc')
metahead='kTelephonyMetaTypes/dialer-types.h'
for f in xml.glob('*.xml'):
 t=f.stem.split('.')[-1]
 base=t.lower() if t!='Player' else 'mprisplayer'
 run(qt/'bin/qdbusxml2cpp','-i',metahead,'-p',base+'interface',f)
 if t not in ['Player','VoiceMailUtils']:
  header=re.sub(r'(?<!^)([A-Z])',r'-\1',t).lower()+'.h'
  run(qt/'bin/qdbusxml2cpp','-i',header,'-l',t,'-a',base+'adaptor',f)
base=src[3]/'qml'
qml=sorted(base.rglob('*.qml'))
uri='org.kde.plasma.dialer'
write('qmldir','module '+uri+'\n'+''.join(f'{p.stem} 1.0 {p.relative_to(base)}\n' for p in qml))
write('dialer.qrc','<RCC><qresource prefix="/qt/qml/org/kde/plasma/dialer"><file>qmldir</file>'+''.join(f'<file alias="{p.relative_to(base)}">{p}</file>' for p in qml)+'</qresource></RCC>')
run(qt/'libexec/rcc','dialer.qrc','-o','qrc.cpp')
run(qt/'libexec/moc',*flags[:-2],src[3]/'main.cpp','-o','main.moc')
n=['rule cxx','  command = '+quote(cpp+flags)+' -std=c++20 -O1 -fPIC -MMD -MF $out.d $extra -c $in -o $out','  depfile = $out.d','  deps = gcc','  description = CXX $out','rule ld','  command = '+quote(cpp+['--sysroot='+str(U.parent)])+' $in -o $out $opts -L'+str(U/'lib')+' -Wl,--as-needed,-z,defs,-z,relro,-z,now -Wl,--allow-shlib-undefined -L/usr/aarch64-linux-gnu/lib -Wl,-l:libstdc++.so.6','  description = LINK $out']
libs='KF6ModemManagerQt KF6Service KF6KIOGui KF6KIOCore KF6Notifications KF6Crash KF6DBusAddons KF6I18nQml KF6I18n KF6People KF6PeopleBackend KF6ConfigGui KF6ConfigCore KF6Contacts KF6CoreAddons KF6WindowSystem Qt6QuickControls2 Qt6Multimedia Qt6Quick Qt6Qml Qt6Gui Qt6Sql Qt6DBus Qt6Core phonenumber callaudio-0.1 gio-2.0 gobject-2.0 glib-2.0 mm-glib protobuf'
compiled=set()
for i,(name,subs) in enumerate(zip(['modem-daemon','kde-telephony-daemon','libKTelephonyPluginDeclarative.so','plasma-dialer'],['deviceutilsadaptor ussdutilsadaptor callutilsadaptor','config deviceutilsinterface callutilsinterface callhistorydatabaseinterface contactutilsadaptor dialerutilsadaptor callhistorydatabaseadaptor mprisplayerinterface','deviceutilsinterface voicemailutilsinterface ussdutilsinterface callhistorydatabaseinterface callutilsinterface dialerutilsinterface contactutilsinterface','config qrc'])):
 sources=list(src[i].glob('*.cpp'))+[out/(x+'.cpp') for x in subs.split()]
 headers=list(src[i].glob('*.h'))+[out/(x+'.h') for x in subs.split() if x!='qrc']
 if i in (1,2):sources+=list(mapper.glob('*.cpp'));headers+=list(mapper.glob('*.h'))
 if i!=3:headers+=[meta/metahead]
 for h in headers:
  if not re.search('Q_OBJECT|Q_NAMESPACE|Q_GADGET',h.read_text()):continue
  mo=out/('moc_'+h.stem+'.cpp')
  run(qt/'libexec/moc',*flags[:-2],h,'-o',mo)
  if not any(('#include "'+mo.name+'"') in s.read_text() for s in sources):sources.append(mo)
 if i==3:
  write('types.cpp','''#include <QtQml/qqml.h>
#include "lockscreenutils.h"
#include "ringtoneutils.h"
#include "contactcontroller.h"
static void reg() {
 qmlRegisterTypesAndRevisions<LockScreenUtils,RingtoneUtils,ContactController>("org.kde.plasma.dialer",1);
}
Q_COREAPP_STARTUP_FUNCTION(reg)
''')
  sources.append(out/'types.cpp')
 objs=[]
 for f in sorted(sources):
  obj=(str(i)+'_' if f.stem=='main' else '')+f.stem+'.o'
  if obj not in compiled:n.append(f'build {obj}: cxx {f}')
  if obj=="3_main.o":n.append("  extra = -include QWindow")
  compiled.add(obj);objs.append(obj)
 n+=['build '+name+': ld '+' '.join(objs),'  opts = '+('-shared ' if i==2 else '')+' '.join('-l'+x for x in libs.split())]
write('build.ninja','\n'.join(n)+'\n')
