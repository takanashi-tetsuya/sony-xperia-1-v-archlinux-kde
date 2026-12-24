const bus='org.xperia.Android';
const windows=workspace.stackingOrder.filter(w=>w.normalWindow && !w.deleted &&
    String(w.resourceClass)==='com.android.settings');
print("XperiaNavigation restore matches "+windows.length);
function activate() {
    const w=windows.pop();
    if(!w){callDBus(bus,'/Android',bus,'StartSettings');return;}
    callDBus(bus,'/Android',bus,'IsAndroid',Number(w.pid),function(ok){
        if(!ok || !w || w.deleted) {activate();return;}
        if (workspace.showingDesktop) workspace.showingDesktop=false;
        w.minimized=false;
        workspace.activeWindow=w;
        print('XperiaNavigation restored '+(workspace.activeWindow===w));
    });
}
activate();
