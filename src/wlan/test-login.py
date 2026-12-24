"""Synthetic reports for the development login evidence checker."""
from pathlib import Path
import runpy

check = runpy.run_path(str(Path(__file__).with_name('verify-login.py')))['check']
before = '''session-bus 0 wallet-service 0 kded 0
secret-service 0 ksecret-compat 0
local-wallet-count 0'''
login = '''kwallet-pam 6.8.4-1
plasma-login-manager 6.8.4-1
ActiveState=active
SubState=running
Result=success
NRestarts=0
ExecMainStatus=0
xperia kwin_wayland
xperia plasmashell
xperia ksecretd
Service=plasmalogin
Type=wayland
Result=success
ExecMainStartTimestampMonotonic=35177
ExecMainStatus=0
pam-instance yes'''
profile = '''session-bus 0 wallet-service 1 kded 1
secret-service 1 ksecret-compat 1
wallet-enabled 1
network-wallet 1 open 1
ksecret-default 1
local-wallet-count 1'''
check(before,login,profile)
check(before.replace('count 0','count 1'),login,profile,False)
for bad in [
    (profile, login, profile),
    (before, login.replace('Service=plasmalogin','Service=plasmalogin-autologin'), profile),
    (before, login.replace('yes','unknown'), profile),
    (before, login.replace('35177','0'), profile),
    (before, login.replace('Result=success','Result=failed',1), profile),
    (before, login, profile.replace('open 1','open 0')),
    (before, login, profile.replace('default 1','default 0')),
    (before, login, profile, False),
]:
    try:
        check(*bad)
    except ValueError:
        continue
    raise AssertionError('unexpected successful login check')
print('Synthetic login report validation OK')
