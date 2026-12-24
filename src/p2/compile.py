from pathlib import Path as P
import os, subprocess as sp, re, shlex
S=P('../spacebar').resolve()
U=P('root/usr').resolve()
out=P('sms').resolve()
os.chdir(out)
(out/"headers").mkdir(exist_ok=True)
cross=P(os.environ['D'])/'candidate/fingerprint/cross/usr'
qt=P('/usr/lib/qt6')
lib=S/'lib'
src=[S/'src',S/'daemon',lib,lib/'telephonySupport',lib/'database',lib/'mms']
inc=U/'include'
includes=[out,out/"headers",*src,inc/"FutureSQL6",inc/"qcoro6",inc/"qcoro6/QCoro",inc/"qcoro6/qcoro",inc/'qt6',*sorted((inc/'qt6').glob('Qt*')),*sorted((inc/'KF6').glob('*')),inc/'libcallaudio-0.1',inc/'glib-2.0',U/'lib/glib-2.0/include',inc/'libmm-glib',inc/'ModemManager',inc/'libqmi-glib',inc]
defs=['-DQT_NO_CAST_FROM_ASCII','-DQT_NO_DEBUG_OUTPUT','-DQT_NO_DEBUG','-DQT_NO_KEYWORDS','-DTRANSLATION_DOMAIN="spacebar"']
flags=defs+['-I'+str(p) for p in includes if p.is_dir()]
cpp=[cross/'bin/aarch64-linux-gnu-g++-15','-B/usr/aarch64-linux-gnu/lib/','-B/usr/aarch64-linux-gnu/bin/','-B/usr/lib/gcc-cross/aarch64-linux-gnu/15/', '-isystem',cross/'aarch64-linux-gnu/include/c++/15','-isystem',cross/'aarch64-linux-gnu/include/c++/15/aarch64-linux-gnu','-isystem','/usr/aarch64-linux-gnu/include']
flags.remove('-I'+str(inc))
flags+=['-idirafter',str(inc)]
def quote(lst):return shlex.join([str(p) for p in lst])
def run(*args):sp.run(args,check=True)
def write(p,s):
 p=P(p)
 if not p.exists() or p.read_text()!=s:p.write_text(s)
write('version.h','#define SPACEBAR_VERSION_STRING "6.8.4"\n')
cfg=lib/'config'
write('settingsmanager.kcfg',(cfg/'settingsmanager.kcfg').read_text().replace('<entry name="autoDownload" type="Bool">\n            <label>Auto download messages</label>\n            <default>true','<entry name="autoDownload" type="Bool">\n            <label>Auto download messages</label>\n            <default>false'))
run('/usr/lib/libexec/kf6/kconfig_compiler_kf6','settingsmanager.kcfg',cfg/'settingsmanager.kcfgc')
run(qt/'bin/qdbusxml2cpp','-i','database.h','-p','daemoninterface',src[1]/'org.kde.spacebar.Daemon.xml')
for r in (src[0]/'resources.qrc',lib/'database/migrations.qrc'):
 if r.name=='resources.qrc':
  import xml.etree.ElementTree as ET
  doc=ET.parse(r)
  for node in doc.iter('file'):
   path=r.parent/node.text
   assert node.get('alias')
   if path.name=='NewConversationContactsList.qml':
    qml=path.read_text()
    assert qml.count('contactsList.headerItem.height')>=2
    write(path.name,qml.replace('contactsList.headerItem.height','(contactsList.headerItem?.height ?? 0)'))
    path=out/path.name
   node.text=str(path)
  r=out/r.name
  doc.write(r,encoding='utf-8')
 run(qt/'libexec/rcc','-name',r.stem,r,'-o',r.stem+'.cpp')
n=['rule cxx','  command = '+quote(cpp+flags)+' -std=c++20 -O1 -fPIC -MMD -MF $out.d -c $in -o $out','  depfile = $out.d','  deps = gcc','  description = CXX $out','rule ld','  command = '+quote(cpp+['--sysroot='+str(U.parent)])+' $in -o $out $opts -L'+str(U/'lib')+' -Wl,--as-needed,-z,defs,-z,relro,-z,now -Wl,--allow-shlib-undefined -L/usr/aarch64-linux-gnu/lib -Wl,-l:libstdc++.so.6','  description = LINK $out']
libs='KF6ModemManagerQt KF6Service KF6KIOGui KF6KIOCore KF6Notifications KF6Crash KF6DBusAddons KF6I18nQml KF6I18n KF6People KF6PeopleBackend KF6ConfigGui KF6ConfigCore KF6Contacts KF6CoreAddons KF6WindowSystem Qt6QuickControls2 Qt6Quick Qt6Qml Qt6Gui Qt6Sql Qt6DBus Qt6Widgets Qt6Concurrent Qt6Network Qt6Core phonenumber mm-glib protobuf QCoro6Core QCoro6DBus futuresql6 curl cares'
compiled=set()
for i,name in enumerate(('spacebar','spacebar-daemon')):
 dirs=[src[i],*src[2:5]]+([src[5]] if i else [])
 sources=[f for d in dirs for f in sorted(d.glob('*.cpp'))]+[out/'migrations.cpp',out/'settingsmanager.cpp']
 if not i:sources.extend([out/'resources.cpp',out/'daemoninterface.cpp'])
 for h in [f for d in dirs for f in sorted(d.glob('*.h'))]+[out/'settingsmanager.h']+([] if i else [out/'daemoninterface.h']):
  if not re.search(r'Q_OBJECT|Q_GADGET|Q_NAMESPACE',h.read_text()): continue
  mo=out/('moc_'+h.stem+'.cpp')
  run(qt/'libexec/moc',*flags[:-2],h,'-o',mo)
  if '#include "' + mo.name + '"' not in (out/'settingsmanager.cpp').read_text():sources.append(mo)
 objs=[]
 for f in sources:
  if f.name=='channelhandler.cpp':
   t=f.read_text()
   a=t.index('    // prefer locale country code')
   b=t.index('\n}',a)
   write(f.name,t[:a]+"""    // SIM and Plasma locales may differ on non-English carrier networks.
    if (m_interface->isValid()) {
        const QString region = m_interface->countryCode();
        if (region.size() == 2) PhoneNumber::setCountryCode(region);
    }"""+t[b:])
   f=out/f.name
  if f.name=='channellogger.cpp':
   t=f.read_text()
   a=t.index('    // Delete message from modem')
   b=t.index('    const PhoneNumberList',a)
   t=t[:a]+"""    // Leave the source in place until local SMS processing completes.
    const QString smsPath = msg->uni();
    if (text.isEmpty()) ModemController::instance().deleteMessage(smsPath);

"""+t[b:]
   save='co_await saveMessage(phoneNumberList, datetime, text);'
   assert t.count(save)==1
   write(f.name,t.replace(save,save+'\n        ModemController::instance().deleteMessage(smsPath);'))
   f=out/f.name
  obj=(str(i)+'_' if f.stem=='main' else '')+f.stem+'.o'
  if obj not in compiled:n.append(f'build {obj}: cxx {f}')
  compiled.add(obj);objs.append(obj)
 n+=['build '+name+': ld '+' '.join(objs),'  opts = '+' '.join('-l'+x for x in libs.split())]
write('build.ninja','\n'.join(n)+'\n')
