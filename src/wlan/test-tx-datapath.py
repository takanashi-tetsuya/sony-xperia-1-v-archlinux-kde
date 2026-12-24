from pathlib import Path
from runpy import run_path

decode = run_path(str(Path(__file__).with_name('tx-datapath.py')))['decode']
report = """datapath tx_wbm_rel_source 0:20 1:0 2:0 3:30 4:0
datapath tqm_rel_reason 0:3 1:27 2:0 3:0 4:20 5:0 6:0 7:0 8:0 9:0 10:0 11:0 12:0 13:0 14:0
datapath fw_tx_status 0:3 1:27 2:0 3:0 4:0 5:0 6:0
datapath tx_enqueued 0:4 1:0 2:46 3:0
datapath tx_completed 0:3 1:0 2:20 3:0
datapath pending 0 0
"""
assert decode(report) == dict(enqueued=50, pending=0, tqm_acked=0, tqm_aged=20,
                              tqm_other=0, fw_ok=3, fw_drop=27, fw_other=0)
mixed = report.replace('0:3 1:27 2:0 3:0 4:20', '0:21 1:28 2:0 3:0 4:1')
mixed = mixed.replace('2:46', '2:48').replace('pending 0 0', 'pending 0 2')
assert decode(mixed) == dict(enqueued=52, pending=2, tqm_acked=18, tqm_aged=1,
                              tqm_other=1, fw_ok=3, fw_drop=27, fw_other=0)
for bad in (report * 2, report.split('datapath pending')[0],
            report.replace('0:20 1:0', '0:19 1:1'), report.replace('2:46', '2:47'),
            report.replace('2:20', '2:19'), report.replace('2:46', '1:46'),
            report.replace('0:3 1:27', '0:4 1:26', 1),
            report.replace('3:30', '3:31'), report.replace('4:20', '4:21')):
    try:
        decode(bad)
    except ValueError:
        continue
    raise AssertionError('accepted invalid counters')
print('TQM/FW split and snapshot consistency OK')
