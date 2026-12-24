"""Generate WCN7850 trace policy. No firmware, RF board or regulatory input."""
import hashlib
import sys

# (event source, selector, active masks); trailing zero masks are implicit.
UMAC = [
    ('cxc_eb0',2,6,0x7b80), ('reo_eb0',4,0,0x1e003fc0),
    ('tqm_eb0',5,0,0x87c00000), ('tcl_eb0',6), ('wbm_eb0',7),
    ('cxc_eb1',8), ('tcl_eb1',9), ('reo_eb1',10), ('tqm_eb1',11),
    ('wbm_eb1',12), ('pmm',13), ('mxi',14,0x3922234), ('lpm',15,0x30)
]
DMAC = [
    ('txdma_eb0',1,0x240), ('txdma_eb1',2,0x212220,0xaf0),
    ('txdma_eb2',3,0x12220,0xaf0), ('rxdma_eb0',4,0x9320203f,0x2c000008),
    ('rxdma_eb1',5,0x708f), ('txole_eb0',6), ('txole_eb1',7,0x781f0734,6),
    ('txole_eb2',8,0x781f0734,6), ('rxole_eb0',9,0x39f),
    ('rxole_eb1',10,15), ('rxole_eb2',11), ('crypto',12),
    ('mxi',13,0x2122234), ('sfm_eb0',14), ('txmon_eb0',18), ('txmon_eb1',19)
]
PMAC = [
    ('hwsch',1,0x3ffff7,0x30000), ('pdg',2,0xe430f87,0x622856e),
    ('txpcu_eb0',8,0xfffffff7,0x1eff), ('rxpcu_eb0',9,0x10060217,0x1f24500),
    ('rri',10), ('ampi',11,0x69c07), ('mxi',13,0x3122234), ('pmcmn',14,8),
    ('txpcu_eb1',16), ('sfm_eb1',18,0x40000003,0x7f8), ('rxpcu_eb1',19),
    ('hwmlo',28,0x1c100004)
]
PHY = [
    ('tpc',3), ('cal',4), ('impcorr',5), ('mpi',6,6), ('fft',7), ('txtd',8),
    ('pmi',9,30), ('rxtd',10,10,0x110), ('demfront',11), ('pcss',12,125),
    ('txfd',13), ('robe',14), ('dmac_0_1',16), ('dmac_2_3',17),
    ('dmac_4_5',18), ('dmac_6',19), ('eos',0)
]

def block(name, records):
    phy = name.startswith('phya')
    yield f'subsys_cfg_start:{name};'
    if phy:
        yield 'data_tlv:1;'
    elif name != 'umac':
        yield 'swevt:0x0,0xFFFFFFFF,0xFFFFFFFF,0x00000000,0x00000000;'
    for label, source, *masks in records:
        width = 2 if phy else 4
        masks += [0] * (width - len(masks))
        fields = [hex(source)] + [f'0x{x:08X}' if phy else hex(x) for x in masks]
        yield label + ':' + ','.join(fields) + ';'
    if not phy:
        yield 'memw:0x0;'
    yield f'subsys_cfg_end:{name};'

def sequence(name, rows):
    yield 'seq_start;'
    yield f'seq_type:{name};'
    yield from rows
    yield 'seq_end;'

def policy():
    yield from sequence('mem_req', ['sink:etb_lp,0x1,0x1000;', 'sw_pwr_mask:0x35;'])
    macs = [('umac', UMAC), ('dmac', DMAC), ('pmac0', PMAC), ('pmac1', PMAC)]
    yield from sequence('mac_event_trace', (row for n, rec in macs for row in block(n, rec)))
    yield from sequence('phy_event_trace', (row for i in range(2) for row in block(f'phya{i}', PHY)))
    yield from sequence('lpm_trace', ['re_filter:0x0,0x0,0x10000,0xC00;', 'fe_filter:0x0,0x0,0x10000,0x0;'])

def normalize(line):
    name, sep, args = line.removesuffix(';').partition(':')
    if not sep:
        return line
    return name + ':' + ','.join(str(int(a, 16)) if a.startswith('0x') else a for a in args.split(','))

if __name__ == '__main__':
    lines = list(policy())
    canonical = '\n'.join(map(normalize, lines)) + '\n'
    if len(lines) != 124 or hashlib.sha256(canonical.encode()).hexdigest() != '35fdcf3bb03651dbaabb9ffd193843370f7364bfb5b07d3c1e2ad4faeab236fd':
        sys.exit('unexpected trace policy')
    print('\n'.join(lines))
