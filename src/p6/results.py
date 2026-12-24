"""Check non-secret commissioning results, not fingerprint authentication."""
from pathlib import Path
import sys
if not __debug__ or len(sys.argv)!=2 or not sys.argv[1].isdecimal():
    sys.exit('results.py IMAGE_NUMBER')
base=Path(__file__).resolve().parents[2]/'build/p6'
def read(stage):
    return (base/f'dev{sys.argv[1]}-{stage}.log').read_text().splitlines()
health=read('health')
state=read('fp')
for flag in ('Slot b: marked successful.', 'slot-success inactive','pdx234-session active',
             'speaker protection ready','ModemManager active','iio-sensor-proxy active'):
    assert flag in health,flag
assert not any(s.startswith('failed ') for s in health)
for flag in ('PAM fprintd installed','tee0','tee_fp','run-persist.mount active',
             'pdx234-gatekeeper.socket active','reader found','i 20','fprintd active',
             'pdx234-egis-fs active','pdx234-egis-time active','goodix-secure-storage active',
             'xperia-enroll.socket active','enroll CLI present','KDE auth worker present',
             'daemon image match','libfprint image match','helper image match','storage image match',
             'device claimed','device released'):
    assert flag in state,flag
assert any(s in state for s in ('broker new','broker configured'))
assert any(f'listed {n}' in state and f'enrolled {n}' in state for n in range(6))
print('ET617, QTEE and local seat ready. No biometric verification inferred.')
