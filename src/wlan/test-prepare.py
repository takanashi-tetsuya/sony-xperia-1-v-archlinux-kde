import runpy
from tempfile import TemporaryDirectory
from pathlib import Path

capable = runpy.run_path(str(Path(__file__).with_name('prepare')))['capable']
support = 'WoWLAN support:\n * wake up on disconnect'
with TemporaryDirectory() as tmp:
    sys = Path(tmp)
    phy = sys / 'phy0'
    phy.mkdir()
    ep = sys / '0000:01:00.0'
    ep.mkdir()
    (phy / 'device').symlink_to(ep)
    (ep / 'device').write_text('0x1107')
    (ep / 'vendor').write_text('0x17cb')
    prop = sys / 'firmware/devicetree/base/soc@0/pcie@1c00000/qcom,drv-supported'
    prop.parent.mkdir(parents=True)
    prop.touch()
    link = sys / 'bus/rpmsg/drivers/qcom-pcie-drv/glink.pcie_drv.-1.-1'
    link.parent.mkdir(parents=True)
    (sys / 'name').write_text('pcie_drv')
    (sys / 'interrupts').write_text('qcom_pcie_wake')
    assert not capable(sys,phy,support)
    link.symlink_to(sys)
    assert capable(sys,phy,support)
    assert not capable(sys,phy,'')
    (sys / 'interrupts').write_text('')
    assert not capable(sys,phy,support)
    (sys / 'interrupts').write_text('qcom_pcie_wake')
    prop.unlink()
    assert not capable(sys,phy,support)
print('Wi-Fi wake eligibility checks passed')
wake_policy = runpy.run_path(str(Path(__file__).with_name('prepare')))['wake_policy']
with TemporaryDirectory() as tmp:
    base = Path(tmp)
    assert wake_policy(base)==0
    (base/'nm-trial').mkdir()
    assert wake_policy(base)==0
    (base/'nm-trial/daemon.sha256').touch()
    assert wake_policy(base)==0
    (base/'nm-trial/retain-station').touch()
    assert wake_policy(base)==4
    (base/'nm-trial/daemon.sha256').unlink()
    assert wake_policy(base)==0
    defaults = runpy.run_path(str(Path(__file__).with_name('prepare')))['defaults']
    trial = base/'nm-trial'
    (trial/'daemon.sha256').touch()
    (trial/'awake-station').touch()
    assert 'powersave' not in defaults(base)
    (trial/'retain-station').unlink()
    assert 'powersave' not in defaults(base)
    (trial/'wow-once').touch()
    assert defaults(base).endswith('wifi.wake-on-wlan=0\nwifi.powersave=2\n')
    (trial/'awake-station').unlink()
    assert 'powersave' not in defaults(base)
