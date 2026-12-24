"""Verify state transitions on the paired test device, without reading private data."""
from pathlib import Path
import sys
if not __debug__:
    sys.exit("assertions required")
folder=Path(__file__).resolve().parents[2]/'build/p6'
def check(stage,required,forbidden=()):
    flags=set((folder/(stage+'.log')).read_text().splitlines())
    for flag in required:
        assert flag in flags, (stage,flag)
    for flag in forbidden:
        assert flag not in flags, (stage,flag)

old=['account L','initial eligible','trial unlock']
new=['account P','hardware credential present']
check('dev72-initial',old+['listed 0'],new)
check('dev72-created',new+['listed 0','xperia-first.service inactive'],old[:2])
check('dev72-enrolled',new+['listed 1'],old[:2])
check('dev73-initial',new+['listed 1','locker configured','pdx234-gatekeeper.socket active',
    'goodix-secure-storage.service active'],old)
check('dev73-wake',['locker visible','LockedHint=yes'])
print('Enrollment persisted after reboot. Unlock outcomes require physical testing.')
