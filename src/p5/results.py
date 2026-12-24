"""Verify pre/post route metadata from paired test images. No sample data."""
from pathlib import Path
import sys

if len(sys.argv)!=2 or not sys.argv[1].isdecimal() or not __debug__:
    raise SystemExit('Run results.py with a test image number and assertions enabled')
log=Path(__file__).resolve().parents[2]/'build/p5'
def read(op):
    lines=(log/f'{op}{sys.argv[1]}.log').read_text().splitlines()
    return [line for line in lines if not line.startswith('Connection successfully activated')]

before=read('check')
assert before==read('after'), 'route, activity or volume changed'
for line in ('pdx234-audio active','pipewire active','wireplumber active',
             'pdx234-speaker-limit active','native policy True','xperia.policy pdx234',
             'api.alsa.soft-mixer True','api.alsa.use-ucm True','speaker ceiling dry-run True',
             'ready True DAP available True','calls 0 streams 0 0'):
    assert line in before,line
for name in ('Xperia-PDX234','HiFi','VoiceCall'):
    assert f'UCM {name}.conf image True' in before
mic=read('sound-profiles')
for i,pair in enumerate(('4 2','6 2','2 2'),1):
    assert f'selected HiFi (Mic{i}, Speaker) mux {pair}' in mic
assert mic.count('source s24-32le 2ch 48000Hz')==3 and 'profile restored True' in mic
silence=read('sound-silence')
assert all(item in silence for item in ('L protection OK','R protection OK','silence complete'))
assert any('S16_LE' in item and 'channels: 2 rate: 48000' in item for item in silence)
voice=read('voice-probe')
assert voice.count('format: S24_LE')==2 and voice.count('rate: 48000 (48000/1)')==2
assert 'mic switch OK, RCV 1 muted output 0' in voice and 'restored True off' in voice
print('OK Xperia UCM, WP, limiter dry run, 3 input routes, speaker protection, voice PCM, restoration')
