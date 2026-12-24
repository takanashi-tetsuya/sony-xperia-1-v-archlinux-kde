"""User-initiated dmail client. Neither controls data nor competes with dmail."""
import re
from datetime import datetime
import dbus
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot

SERVICE='org.dmail'
PATH='/org/dmail'
MODEM='org.dmail.Modem1'
VOICE='org.dmail.Voice1'
SMS='org.dmail.Messages1'
PROPS='org.freedesktop.DBus.Properties'


def number(text):
    value=re.sub(r'[ ()-]','',text)
    return value if re.fullmatch(r'\+?[0-9]{1,18}',value) else ''


def stamp(ts):
    try:return datetime.fromtimestamp(int(ts)).strftime('%m/%d %H:%M') if ts else ''
    except (ValueError,OSError,OverflowError):return ''


class Phone(QObject):
    status=pyqtSignal(str)
    audio=pyqtSignal(str,int,bool)
    calls=pyqtSignal('QVariantList')
    threads=pyqtSignal('QVariantList')
    messages=pyqtSignal('QVariantList')
    notice=pyqtSignal(str)
    finished=pyqtSignal(str,bool)
    def __init__(self):
        super().__init__()
        self.bus=dbus.SystemBus()
        self.obj=self.bus.get_object(SERVICE,PATH,introspect=False,follow_name_owner_changes=True)
        self.bus.add_signal_receiver(self.changed,'PropertiesChanged',PROPS,SERVICE,PATH)
        for name in ('MessageReceived','MessageChanged','ConversationRead','ConversationDeleted'):
            self.bus.add_signal_receiver(self.reload,name,SMS,SERVICE,PATH)
        self.session=dbus.SessionBus()
        self.session.add_signal_receiver(self.audioChanged,'Changed','org.xperia.Voice','org.xperia.Voice','/org/xperia/Voice')
        self.pending=False
        self.thread=None
        self.known={}
        self.alive=False
        self.refresh=QTimer(self)
        self.refresh.timeout.connect(self.poll)
        self.epoch=0

    def request(self,iface,method,sig,args,reply,failed=None):
        def error(e):
            if failed:failed()
            else:self.notice.emit('服務未就緒，請稍後再試')
        try:
            self.bus.call_async(SERVICE,PATH,iface,method,sig,args,reply,error,timeout=15)
        except dbus.DBusException as e:error(e)

    def changed(self,interface,*args):
        if self.alive and interface in (VOICE,MODEM):
            self.poll()

    @pyqtSlot(bool)
    def active(self,on):
        self.alive=on
        if on:
            self.poll()
            self.refresh.start(8000)
            self.reload()
        else:self.refresh.stop()

    def poll(self):
        self.request(PROPS,'GetAll','s',[MODEM],self.signal_info,
                     lambda:self.status.emit('數據機暫時無法連線'))
        self.request(PROPS,'Get','ss',[VOICE,'Calls'],self.showcalls,
                     lambda:self.showcalls([]))

    def signal_info(self,v):
        self.status.emit('SIM {}   ·   {}   ·   {}   ·   IMS {}'.format(
            int(v['SimSlot']) if v.get('SimSlot') else '–',str(v.get('Technology','–')).upper(),
            '漫遊' if v.get('Roaming') else '已註冊' if v.get('Attached') else '未註冊',
            {'registered':'已註冊','off':'關閉','registering':'註冊中'}.get(v.get('Ims'), '–')))

    def showcalls(self,rows):
        self.known={int(r[0]):(str(r[1]),str(r[3])) for r in rows}
        if rows:self.getAudio()
        self.calls.emit([dict(cid=i,peer=n or '私人號碼',phase=p) for i,(n,p) in self.known.items()])

    @pyqtSlot(str)
    def select(self,peer):
        self.thread=peer
        self.messages.emit([])
        self.reload()

    def reload(self,*args):
        if self.thread is None or not self.alive:return
        self.epoch+=1
        current=self.epoch
        def threads(rows):
            if current!=self.epoch:return
            self.threads.emit([dict(peer=str(p),summary=str(s)[:160],when=stamp(t),unread=int(n))
                               for p,s,t,_,n in rows])
        def entries(rows):
            if current!=self.epoch:return
            self.messages.emit([dict(outgoing=bool(o),body=str(s),when=stamp(t),state=str(st))
                                for _,o,s,t,st in reversed(rows)])
        if self.thread:
            self.request(SMS,'ListMessages','sxu',[self.thread,0,100],entries)
        else:self.request(SMS,'ListConversations','',[],threads)

    @pyqtSlot()
    def keyboard(self):
        # Called once on a touch in an active editor. KWin owns the visibility
        # policy. Do not reopen a keyboard the user has just hidden.
        if not self.alive:return
        try:
            obj=dbus.SessionBus().get_object('org.kde.KWin','/VirtualKeyboard',introspect=False)
            api='org.kde.kwin.VirtualKeyboard'
            state=dbus.Interface(obj,PROPS).GetAll(api,timeout=.5)
            if not (state['active'] and state['activeClientSupportsTextInput'] and state['mode']) or state['visible']:return
            vk=dbus.Interface(obj,api)
            if vk.willShowOnActive(timeout=.5):vk.forceActivate(timeout=.5)
        except (dbus.DBusException,KeyError):pass

    @pyqtSlot(str,result=bool)
    def valid(self,text):return bool(number(text))

    @pyqtSlot(str,str,str)
    def confirm(self,kind,peer,text):
        dest=number(peer)
        if self.pending or not dest:return
        if kind=='sms' and text.strip():
            cmd=SMS,'Send','ss',[dest,text]
        elif kind=='dial' and not self.known:
            cmd=VOICE,'Dial','s',[dest]
        else:
            self.finished.emit(kind,False)
            return
        self.pending=True
        def done(ok):
            self.pending=False
            self.finished.emit(kind,ok)
            self.poll()
            self.reload()
        self.request(*cmd,lambda *_:done(True),lambda:done(False))

    @pyqtSlot(int,str)
    def control(self,cid,action):
        call=self.known.get(cid)
        if not call or action not in ('Answer','Hangup'):return
        if action=='Answer' and call[1] not in ('incoming','waiting'):return
        def verify(rows):
            found=next((r for r in rows if int(r[0])==cid),None)
            if not found or (str(found[1]),str(found[3]))!=call:
                self.poll()
                return
            self.request(VOICE,action,'y',[cid],self.poll)
        self.request(PROPS,'Get','ss',[VOICE,'Calls'],verify)

    @pyqtSlot(int,bool)
    def setAudio(self,volume,muted):
        if not 0<=volume<=7 or not self.known:return
        dbus.SessionBus().call_async('org.xperia.Voice','/org/xperia/Voice','org.xperia.Voice',
            'Set','ub',[volume,muted],lambda:None,lambda e:self.notice.emit('通話音訊設定失敗'),timeout=4)

    def getAudio(self):
        dbus.SessionBus().call_async('org.xperia.Voice','/org/xperia/Voice','org.xperia.Voice',
            'Status','',[],self.audioChanged,lambda e:self.audioChanged('error',0,False),timeout=4)

    def audioChanged(self,state,volume,muted):
        self.audio.emit(str(state),int(volume),bool(muted))

    @pyqtSlot(int,str)
    def dtmf(self,cid,text):
        if not re.fullmatch('[0-9*#]',text):return
        call=self.known.get(cid)
        if not call or call[1]!='active':return
        def check(rows):
            if any(int(r[0])==cid and (str(r[1]),str(r[3]))==call for r in rows):
                self.request(VOICE,'SendDtmf','ys',[cid,text],lambda:None)
        self.request(PROPS,'Get','ss',[VOICE,'Calls'],check)
