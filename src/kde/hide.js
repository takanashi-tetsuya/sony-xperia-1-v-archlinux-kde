const top=workspace.activeWindow;
if(top && String(top.resourceClass)==='com.android.settings'){
    top.minimized=true;
    print('XperiaNavigation minimized '+top.minimized);
}else print('XperiaNavigation settings not active');
