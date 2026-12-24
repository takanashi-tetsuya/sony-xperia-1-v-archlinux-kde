"""Generate and validate the local PDX234 VA voice profile."""
import hashlib, os, struct, sys, tomllib
from pathlib import Path
here=Path(__file__).resolve().parent
out=Path(os.environ.get('PDX234_VOICE_OUT', here.parents[1]/'build/voice'))
sys.path.insert(0,str(here))
sys.path.insert(0,str(out))
import voiceprofile as v
if not __debug__:raise SystemExit('Enable assertions')
v.PORTS['SENARY_MI2S_RX']=147
voice=tomllib.loads((here/'pdx234.toml').read_text())
variant=sys.argv[1] if len(sys.argv)>1 else 'mono'
# Compare only selected audio-processing chains, always with the same endpoints.
presets={
 'linear': ([0x444b,0x4cd2,0x4cd3,0x4458,0x4453], [0x4450,1,0x48a7,2]),
 'monitor': ([0x4453], None),
}
presets['mono']=presets['va24']=presets['linear']
alternatives={'sm':(8,0x41a4,0x07001054),'nn':(15,0x4695,0x07001054),'ef':(19,0x488b,0x07001055)}
for name,(_,instance,_) in alternatives.items():
    presets[name]=([instance],None)
va24=variant in ('va24','mono') or variant in alternatives
assert variant in ('08','09','0f','13','1f') or variant in presets
if variant in presets:
    voice['tx']['drop'],voice['tx']['join']=presets[variant]
voice['tx']['keys'][2][1]=0xad000000+(alternatives[variant][0] if variant in alternatives else 9 if variant in presets else int(variant,16))
acdb=Path(os.environ['D'])/voice['acdb']
levels=v.volume_levels(voice,acdb)
rec=v.record(voice,acdb,1)
channels=v.endpoint_channels(rec,voice['tx']['endpoint'])
if channels!=1:rec=v.record(voice,acdb,channels)
for side,op_id in [('rx',0x0700100a),('tx',0x07001024)]:
    endpoint=voice[side]['endpoint']
    ids={iid:mid for op,dst,src,tok,i,o in v.records(rec) if op==v.GRAPH_OPEN
         for _,pid,b in v.params(v.body(i,o)) if pid==v.MODULES_LIST for _,_,mid,iid in v.modules(b)}
    assert ids[endpoint]==op_id
    print(side,hex(endpoint),hex(op_id),'channels',v.endpoint_channels(rec,endpoint))
assert channels==1 and levels==8
assert ids[0x4671]==0x10101000 and voice['tx']['codec_dma']==[3,1]
if variant in presets:
    assert set(voice['tx']['drop'])<=ids.keys()
    if variant in alternatives:
        _,instance,kind=alternatives[variant]
        assert ids[instance]==kind
        edges=[edge for op,_,_,_,i,o in v.records(rec) if op==v.GRAPH_OPEN
               for _,pid,b in v.params(v.body(i,o)) if pid==v.MODULE_CONN for edge in v.connections(b)]
        assert not any(edge[0]==instance for edge in edges)
        assert sum(edge[2]==instance for edge in edges)==1
    else:
        assert ids[0x4458]==0x07001033 and ids[0x4453]==0x07001054
if va24:
    # Match both active VA decimators to the PDX234 stereo HiFi backend.
    # The physical backend stays stereo. The call converter is separate.
    channels=2
    voice['tx']['format']=[48000,24]
profile=v.build(voice,rec,channels,levels)
magic,ver,n,cmds,rx,tx,hz,bits,mask,vol=struct.unpack_from('<10I',profile)
assert (magic,ver,rx,tx,hz,bits,mask,vol)==(0x4153564d,2,147,110,48000,24,(1<<channels)-1,8)
assert n+40<len(profile) and 0<cmds<=32
# Mirror the wire framing and command-order invariants of q6apm-voice.
mvop,revision,rxlen,txlen=struct.unpack_from('<4I',profile,40)
assert (mvop,revision)==(0x504f564d,1) and n==16+rxlen+txlen
assert min(rxlen,txlen)>0 and len(profile)<=256*1024
cursor=40+n
order=[[],[]]
converted=[]
for seq in range(1,cmds+1):
    kind,graph,target,length,index,reserved=struct.unpack_from('<6I',profile,cursor)
    assert graph in (0,1) and index==seq and reserved==0
    assert kind in range(1,6) and length%8==0 and target in (v.APM,v.VCPM)
    assert (kind in (v.OPEN,v.PREPARE,v.START))==(length==0)
    if graph==1 and kind==v.SET:
        for mid,pid,data in v.params(profile[cursor+24:cursor+24+length]):
            if (mid,pid)==(0x43af,v.HW_EP_MF_CFG):
                assert struct.unpack('<IHHI',data) in ((48000,16,1,1),(48000,24,2,1))
                if va24:
                    pos=profile.index(v.param(mid,pid,data),cursor+24,cursor+24+length)
                    profile=profile[:pos]+v.param(mid,pid,struct.pack('<IHHI',48000,24,2,1))+profile[pos+32:]
            if (mid,pid)==(0x43af,v.CODEC_DMA_INTF_CFG):
                assert struct.unpack('<3I',data)==(3,1,mask)
            if pid==v.VCPM_TX_CHANNELS:
                assert struct.unpack('<2I',data)==(voice['vsid'],channels)
    if variant=='mono' and graph==1 and kind==v.REGISTER:
        # The removed Fluence module used to reduce two mic channels to one.
        # Fold identical DMIC1 samples into mono before Smart Sync. Preserve
        # the original 12-byte structure with zero padding and the VCPM rates.
        data=profile[cursor+24:cursor+24+length]
        assert ids[0x4446]==v.MFC
        for rate in (8000,16000,32000,48000):
            header=struct.pack('<5I',0x4446,v.MFC_OUTPUT_MEDIA_FORMAT,12,0,rate)
            stereo=header+struct.pack('<4H',16,2,1,2)
            if stereo not in data: continue
            assert data.count(stereo)==1 and rate not in converted
            assert struct.unpack_from('<I',data,20)[0]==0xb00000b1
            mono=header+struct.pack('<4H',16,1,3,0)
            data=data.replace(stereo,mono)
            converted.append(rate)
        profile=profile[:cursor+24]+data+profile[cursor+24+length:]
    cursor+=24+length
    assert cursor<=len(profile)
    order[graph].append(kind)
assert cursor==len(profile)
if variant=='mono':
    assert sorted(converted)==[8000,16000,32000,48000]
for side in order:
    assert side[0]==v.OPEN and side[-2:]==[v.PREPARE,v.START]
    assert v.REGISTER in side and set(side[1:-2])=={v.SET,v.REGISTER}
from validate import validate
validate(profile)
path=out/('xperia-va-'+variant+'.bin')
path.write_bytes(profile)
print('Validated',cmds,'commands',len(profile),'bytes',hashlib.sha256(profile).hexdigest())
