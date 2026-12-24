"""Compare a diagnostic image with its matching local clean build."""
from pathlib import Path as P
import sys,hashlib,stat
def scan(n):
    root=P(n)/'tree'/'7.3.7-pdx234-p0'
    assert root.is_dir()
    return {str(f.relative_to(root)):(f.lstat().st_mode, str(f.readlink()) if f.is_symlink() else hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None) for f in root.rglob('*')}
if not __debug__: raise SystemExit("Python assertions required")
assert (P(sys.argv[1])/"prefix").read_bytes()==(P(sys.argv[2])/"prefix").read_bytes()
trial=scan(sys.argv[1]);clean=scan(sys.argv[2])
reviewed_overrides=set()
diff={'libexec/'+x for x in ['rotation-host','rotation.pub','rotation-panel.py','usb_ready.py','kde-check.py','rotation-usb']}|{'systemd/system/'+x+'rotation-test.service' for x in ['', 'multi-user.target.wants/']}
diff.update({"libexec/report","libexec/fix-overlay","libexec/overlay-modes","systemd/system/pdx234-android-setup.service.d","systemd/system/pdx234-android-setup.service.d/20-permissions.conf"})
if "libexec/xperia-imsa" in trial: diff.add("libexec/xperia-imsa")
if "libexec/xperia-observe" in trial: diff.add("libexec/xperia-observe")
if "libexec/sms-check" in trial: diff.update({"libexec/sms-check","libexec/probe.py","libexec/status.py","libexec/arrival.py"})
if "libexec/camera-check" in trial: diff.add("libexec/camera-check")
if "libexec/audio-check.py" in trial: diff.add("libexec/audio-check.py")
if "libexec/haptics" in trial: diff.add("libexec/haptics")
if "libexec/sensor-check" in trial: diff.update({"libexec/sensor-check","libexec/sensor-probe.py","systemd/system/iio-sensor-proxy.service.d/90-trace.conf"})
if "libexec/mm-check" in trial: diff.add("libexec/mm-check")
if "libexec/mobile-test.py" in trial: diff.add("libexec/mobile-test.py")
if "libexec/voice-variant" in trial:diff.update({"libexec/voice-variant","libexec/xperia-va-sm.bin","libexec/xperia-va-nn.bin","libexec/xperia-va-ef.bin"})
if "libexec/voice-path" in trial:diff.add("libexec/voice-path")
if "libexec/voice-test.py" in trial: diff.add("libexec/voice-test.py")
if "libexec/android-check" in trial: diff.add("libexec/android-check")
if "libexec/hide.js" in trial: diff.add("libexec/hide.js")
if "libexec/pdx-view" in trial: diff.update({"libexec/pdx-view","libexec/view","libexec/touch.py","plasma-data/applications/pdx-view.desktop"})
if "libexec/set-clock" in trial: diff.add("libexec/set-clock")
if P(sys.argv[1]).name.startswith("dev"):
    diff={"libexec/"+x for x in ("rotation-host","rotation.pub","usb_ready.py","rotation-usb")}|{"systemd/system/"+x+"rotation-test.service" for x in ("","multi-user.target.wants/")}
    assert "libexec/xperia-first" not in clean
    wlan = P(__file__).with_name("wlan")
    if "libexec/wifi-kcm.so" in trial:
        assert "libexec/nm-trial" in trial
        for key, source, mode in (
            ("libexec/wifi-kcm.so", wlan.parents[1]/"build/pm/wifi-kcm.so", 0o644),
            ("libexec/kcm-prepare", wlan/"kcm-prepare", 0o755),
            ("systemd/system/xperia-wifi-kcm.service", wlan/"xperia-wifi-kcm.service", 0o644),
        ):
            assert key not in clean
            assert trial[key] == (stat.S_IFREG | mode, hashlib.sha256(source.read_bytes()).hexdigest())
            diff.add(key)
        key = "systemd/system/multi-user.target.wants/xperia-wifi-kcm.service"
        assert trial[key] == (stat.S_IFLNK | 0o777, "../xperia-wifi-kcm.service")
        diff.add(key)
    if "libexec/parallel.py" in trial:
        assert "libexec/nm-trial" in trial and "pdx234-mhi.sha256" in trial
        assert "libexec/nm-trial/retain-station" not in trial
        unit = "pdx234-wifi-sleep.service"
        wants = "systemd/system/sleep.target.wants"
        assert trial[wants+"/"+unit] == (stat.S_IFLNK | 0o777, "../"+unit)
        diff.add(wants+"/"+unit)
        if wants not in clean:
            diff.add(wants)
        for key in ("libexec/parallel.py", "systemd/system/pdx234-wifi-rebind.service",
                    "systemd/system/" + unit):
            diff.add(key)
            assert trial[key] == (stat.S_IFREG | 0o644, hashlib.sha256((wlan/P(key).name).read_bytes()).hexdigest())
    if "libexec/nm-trial" in trial:
        assert "pdx234-usb2-trial" in trial
        entry = "libexec/nm-trial"
        override = "systemd/system/NetworkManager.service.d/90-resume.conf"
        diff.update({entry, entry+"/start", entry+"/NetworkManager", entry+"/daemon.sha256", override})
        for key, name in [(entry+"/start", "start"), (override, "90-resume.conf")]:
            assert trial[key][1] == hashlib.sha256((wlan/"nm"/name).read_bytes()).hexdigest()
        retained = entry+"/retain-station"
        if retained in trial:
            assert trial[retained] == (stat.S_IFREG | 0o644, hashlib.sha256(b"").hexdigest())
            diff.add(retained)
        once = entry+"/wow-once"
        if once in trial:
            assert retained not in trial and "libexec/parallel.py" in trial
            assert trial[once] == (stat.S_IFREG | 0o644, hashlib.sha256(b"").hexdigest())
            diff.add(once)
        awake = entry+"/awake-station"
        assert awake not in clean
        if awake in trial:
            assert once in trial and trial[awake] == trial[once]
            diff.add(awake)
        binary = trial[entry+"/NetworkManager"]
        assert binary[0] == stat.S_IFREG | 0o755
        assert trial[entry+"/daemon.sha256"][1] == hashlib.sha256(
            (binary[1]+"  NetworkManager\n").encode()).hexdigest()
    if "pdx234-usb2-trial" in trial:
        assert "pdx234-wlan.sha256" in trial
        assert trial["pdx234-usb2-trial"] == (stat.S_IFREG | 0o644, hashlib.sha256(b"").hexdigest())
        diff.add("pdx234-usb2-trial")
    if "pdx234-wlan.sha256" in trial:
        assert "libexec/login-prepare" in trial
        diff.add("pdx234-wlan.sha256")
        module="kernel/drivers/net/wireless/ath/ath12k/ath12k.ko.zst"
        lines=(next((P(sys.argv[1])/"tree").glob("*/pdx234-wlan.sha256"))).read_text().splitlines()
        sources = [wlan/"ath12k-auth.patch", wlan/"build-ath", wlan/"tx-context.patch"]
        if "libexec/nm-trial/wow-once" in trial:
            sources.extend([wlan/"wow-guard.patch", wlan/"wow-observe.patch"])
        if lines[-2].endswith("  wlan/tx-htt.patch"):
            sources.append(wlan/"tx-htt.patch")
            assert lines[-1].endswith("/htt-trial/ath12k.ko.zst")
        else:
            assert lines[-1].endswith("/pm/ath12k.ko.zst")
        assert len(lines) == len(sources) + 1
        for path,line in zip(sources,lines):
            assert line.split()[0] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert trial[module][1] == lines[-1].split()[0]
        assert trial[module][0] == clean[module][0]
        reviewed_overrides.add(module)
    if "pdx234-mhi.sha256" in trial:
        assert "pdx234-wlan.sha256" in trial
        diff.add("pdx234-mhi.sha256")
        module = "kernel/drivers/bus/mhi/host/mhi.ko.zst"
        records = (next((P(sys.argv[1])/"tree").glob("*/pdx234-mhi.sha256"))).read_text().splitlines()
        assert len(records) == 3
        for path, record in zip((wlan/"mhi-ready.patch", wlan/"build-mhi"), records):
            assert record.split()[0] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert trial[module] == (clean[module][0], records[2].split()[0])
        reviewed_overrides.add(module)
    if "libexec/login-prepare" in trial:
        session = "systemd/system/pdx234-session.service"
        assert clean[session][1] == hashlib.sha256(wlan.parent.joinpath("session.service").read_bytes()).hexdigest()
        assert trial[session][1] == hashlib.sha256((wlan/"login.service").read_bytes()).hexdigest()
        reviewed_overrides.add(session)
        for name in ("login.conf", "login.sha256", "login-prepare", "login-report"):
            diff.add("libexec/"+name)
            assert trial["libexec/"+name][1] == hashlib.sha256((wlan/name).read_bytes()).hexdigest()
        diff.add("login-policy")
        for path, name in (("libexec/login-compositor", "login-compositor"),
                           ("login-policy/kscreenlockerrc", "kscreenlockerrc"),
                           ("systemd/user/plasma-kwin_wayland.service.d/85-login.conf", "login-compositor.conf")):
            diff.add(path)
            assert trial[path][1] == hashlib.sha256((wlan/name).read_bytes()).hexdigest()
        for line in (wlan/"login.sha256").read_text().splitlines():
            digest,name = line.split()
            assert name in {f"{pkg}-6.8.4-1-aarch64.pkg.tar.xz{s}" for pkg in ("plasma-login-manager","kwallet-pam") for s in ("",".sig")}
            diff.add("libexec/"+name)
            assert trial["libexec/"+name][1] == digest
        for name in ("plasma-login-kwin_wayland", "plasma-kwin_wayland"):
            key = f"systemd/user/{name}.service.d/80-pdx234.conf"
            diff.update({key, str(P(key).parent)})
            assert trial[key][1] == hashlib.sha256((wlan/"login-kwin.conf").read_bytes()).hexdigest()
    for path, name in ((wlan/"manager","install-wallet-manager"), (wlan/"wallet.sha256","wallet.sha256")):
        diff.add("libexec/"+name)
        assert trial["libexec/"+name][1] == hashlib.sha256(path.read_bytes()).hexdigest()
    for row in (wlan/"wallet.sha256").read_text().splitlines():
        expected, name = row.split()
        assert name in ("kwalletmanager-26.12.0-1-aarch64.pkg.tar.xz", "kwalletmanager-26.12.0-1-aarch64.pkg.tar.xz.sig")
        diff.add("libexec/"+name)
        assert trial["libexec/"+name][1] == expected
    if "libexec/xperia-verify-trace" in trial:
        diff.add("libexec/xperia-verify-trace")
        assert trial["libexec/xperia-verify-trace"][1] == hashlib.sha256(P(__file__).with_name("p6").joinpath("trace").read_bytes()).hexdigest()
    if "migration" in trial:
        import runpy
        check = runpy.run_path(str(P(__file__).with_name("migration") / "verify.py"))
        diff.update(check["verify"](P(sys.argv[1]) / 'tree/7.3.7-pdx234-p0'))
    if "platform/check" in trial:
        diff.add("platform/check")
        assert trial["platform/check"][1] == hashlib.sha256(P(__file__).with_name("platform").joinpath("check").read_bytes()).hexdigest()
    diff.add("libexec/pm-check")
    diff.add("libexec/bench.py")
    assert trial["libexec/bench.py"][1] == hashlib.sha256(P(__file__).with_name("stability").joinpath("bench.py").read_bytes()).hexdigest()
    assert trial["libexec/pm-check"][1] == hashlib.sha256(P(__file__).with_name("stability").joinpath("pm-check").read_bytes()).hexdigest()
    root = next((P(sys.argv[1]) / "tree").glob("*/libexec"))
    assert (root / "rotation-usb").read_bytes() == P(__file__).with_name("dev-transport").read_bytes()
    assert (root/"rotation.pub").read_text().startswith('restrict,from="10.77.71.1",command="/usr/lib/modules/7.3.7-pdx234-p0/libexec/rotation-usb" ')
    service=(root.parent/"systemd/system/rotation-test.service").read_text()
    for flag in ("DisableForwarding=yes","PermitTTY=no","AuthenticationMethods=publickey","PermitRootLogin=forced-commands-only","ListenAddress=10.77.71.2","Restart=on-failure"):
        assert flag in service
    assert "RuntimeMaxSec" not in service
assert trial.keys()-clean.keys()==diff,trial.keys()-clean.keys()
assert all(trial.get(k)==v for k,v in clean.items() if k!="libexec/android-nav.py" and k not in reviewed_overrides)
if "libexec/android-nav.py" in clean:
    nav=lambda n: next((P(n)/"tree").glob("*/libexec/android-nav.py")).read_text()
    assert nav(sys.argv[1]).replace('if sys.argv[1:]==["hide"]:\n    install("hide");sys.exit(0)\n',"")==nav(sys.argv[2])
assert not any(k.startswith('libexec/rotation') or 'rotation-test' in k or 'test-host' in k for k in clean)
assert "migration" not in clean
assert not any(k.startswith(("libexec/arch.sha","libexec/install-root","libexec/usb_ready","libexec/manifest","libexec/report","libexec/kde-check","libexec/overlay-modes","libexec/fix-overlay","systemd/system/denial.service")) for k in clean)
if 'systemd/system/hapticd.service' in clean:
    assert clean['systemd/system/hapticd.service'][1]=='/dev/null'
    for f in ['xperia-feedback/feedbackd','kde-phone/bin/feedbackd']:
        assert clean[f][0] & stat.S_IXUSR
    for f in ['libexec/72-xperia-feedback.rules','xperia-feedback/schema/gschemas.compiled','xperia-feedback/lib/libgsound.so.0','xperia-feedback/lib/libgmobile.so.0']:
        assert f in clean
    assert 'libexec/haptics' not in clean
if 'systemd/system/steinerd.service' in clean:
    assert clean['systemd/system/steinerd.service'][1]=='/dev/null'
    assert 'libexec/pdx-sensor' not in clean
    assert 'libexec/81-xperia-ssc.rules' in clean
    assert 'systemd/system/systemd-udevd.service.d/81-xperia.conf' in clean
    assert 'ExecStart=' not in next((P(sys.argv[2])/'tree').glob('*/systemd/system/iio-sensor-proxy.service.d/75-xperia.conf')).read_text()
else:
    assert clean['libexec/pdx-sensor'][0] & stat.S_IXUSR
for k in ['libexec/start-mobile','qcom-qms-compat/supervisor']:
    assert clean[k][0] & stat.S_IXUSR
print('Compared',len(clean),'base entries,',len(diff),'test-only entries, overrides:',sorted(reviewed_overrides))
