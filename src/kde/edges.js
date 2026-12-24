// KWin owns edge gestures. Let native applications keep their own edges.
const bus='org.xperia.Android';
let armed=false, epoch=0, previousOverlay=null;
// Android recreates its editor when the virtual display changes size.
// Keep that surface stable, without writing the user's kwinrc.
function overlay(on) {
    if (typeof options === 'undefined' || typeof options.overlayVirtualKeyboardOnWindows !== 'boolean') return;
    if (on && previousOverlay === null) {
        previousOverlay=options.overlayVirtualKeyboardOnWindows;
        options.overlayVirtualKeyboardOnWindows=true;
        print('XperiaNavigation overlay '+options.overlayVirtualKeyboardOnWindows);
    } else if (!on && previousOverlay !== null) {
        options.overlayVirtualKeyboardOnWindows=previousOverlay;
        previousOverlay=null;
    }
}
function android(w) {
    return w && w.normalWindow && !w.deleted && !w.minimized &&
        /^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+)+$/.test(String(w.resourceClass));
}
function back() {
    const w=workspace.activeWindow;
    if (armed && android(w) && !workspace.showingDesktop)
        callDBus(bus,'/Android',bus,'Back',Number(w.pid));
}
const sides=[KWin.ElectricLeft,KWin.ElectricRight];
function disarm(){
    if (armed) sides.forEach(edge=>unregisterTouchScreenEdge(edge));
    armed=false;
}
function changed() {
    const w=workspace.activeWindow, seq=++epoch;
    disarm();
    overlay(false);
    if(!android(w)||workspace.showingDesktop) {
        callDBus(bus,'/Android',bus,'Focus',0);
        return;
    }
    callDBus(bus,'/Android',bus,'Focus',Number(w.pid),function(match){
        if(!match || seq!==epoch || workspace.activeWindow!==w) return;
        overlay(true);
        const ok=sides.map(edge=>registerTouchScreenEdge(edge,back));
        armed=ok.some(Boolean);
        print('XperiaNavigation edge hooks '+ok.join(','));
    });
}
workspace.windowActivated.connect(changed);
if (workspace.showingDesktopChanged) workspace.showingDesktopChanged.connect(changed);
changed();
print('XperiaNavigation ready');
