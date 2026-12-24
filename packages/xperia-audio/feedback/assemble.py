"""Generate a separate diagnostic executable. Production calibration remains intact."""
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
target = Path(sys.argv[1])
source = (target/'speaker-cal.py').read_text()
if source != (here.parent/'speaker-cal.py').read_text():
    raise ValueError("unexpected protection code")


def replace(text, anchor, new):
    if text.count(anchor) != 1:
        raise ValueError(anchor)
    return text.replace(anchor, new)


source = source[:source.index('def initialize():')] + source[source.index('def interrupt('):source.index('if __name__ ==')]
source = replace(source, 'player.stdin.write(bytes(3840))',
                 'player.stdin.write(blocks.popleft() if blocks else bytes(3840))')
source = replace(source, '        print("MUTED_PLAYBACK_COMPLETE", flush=True)',
                 '        feedback(cal, player)')
source += (here/'probe.py').read_text()
commands = (here/'commands').read_text()
if sys.argv[2:] == ['vi']:
    source += (here/'vi/spectrum.py').read_text()
    source = replace(source, 'parameters/vmon_arm', 'parameters/vi_side')
    source = replace(source, 'strip() == "N"', 'strip() == "0"')
    source = replace(source, 'ARM.write_text("1\\n")', 'ARM.write_text(str(selected))')
    source = replace(source, 'blocks.extend(pulse())', 'blocks.extend(stimulus)')
    source = replace(source, 'result = metrics(output.read())',
                     'raw = output.read()\n        result = metrics(raw)\n        if stimulate:\n            print("VI", selected, synchronized(raw), flush=True)')
    source = replace(source, '    need(sys.argv[1:] in (["quiet"], ["tone"]), "mode")',
                     '    need(sys.argv[1] in ("quiet", "tone") and selected in (1, 2), "mode")')
    source = replace(source, 'if sys.argv[1:] == ["tone"]:', 'if sys.argv[1] == "tone":')
    source += '\nselected = int(sys.argv[2])\nstimulus = tuple(burst(selected))\n'
    commands = commands.replace("vmon_arm", "vi_side").replace("feedback TX1", "feedback VI")
    commands = commands[:commands.index("  vmon-quiet|")] + (here/'vi/commands').read_text()
source += '\nbench()\n'
compile(source, 'vmon-test.py', 'exec')
# Check global resolution for the assembled executable without running the entry point.
import dis
import builtins
namespace = {}
from unittest.mock import patch
with patch.object(sys, "argv", ["vmon-test.py", "quiet", "1"]):
    exec(source.removesuffix("bench()\n"), namespace)
for fn in namespace.values():
    if getattr(fn, '__globals__', None) is namespace:
        for op in dis.get_instructions(fn):
            if op.opname == 'LOAD_GLOBAL' and op.argval not in namespace and not hasattr(builtins, op.argval):
                raise NameError(op.argval)
(target/'vmon-test.py').write_text(source)
usb = target/'rotation-usb'
usb.write_text(replace(usb.read_text(), '  health)', commands+'  health)'))
