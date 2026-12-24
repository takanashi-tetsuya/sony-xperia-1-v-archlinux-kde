"""Check the fixed, redacted USB reports. Passwords and entry names are not inputs."""
from pathlib import Path
import sys
import re


def check(before, login, after, first=True):
    previous = 0 if first else 1
    if not re.search(rf'^local-wallet-count {previous}$', before, re.M):
        raise ValueError('unexpected pre-login wallet count')
    if 'wallet-service 0 kded 0' not in before or 'secret-service 0 ksecret-compat 0' not in before:
        raise ValueError('user session already started or unknown')
    for item in ('kwallet-pam 6.8.4-1', 'plasma-login-manager 6.8.4-1',
                 'ActiveState=active', 'SubState=running', 'NRestarts=0',
                 'Service=plasmalogin', 'Type=wayland', 'xperia kwin_wayland',
                 'xperia plasmashell', 'xperia ksecretd', 'pam-instance yes'):
        if item not in login.splitlines():
            raise ValueError('missing login evidence: '+item)
    if not re.search(r'^ExecMainStartTimestampMonotonic=[1-9][0-9]*$',login,re.M):
        raise ValueError('plasma-kwallet-pam.service did not start')
    if login.splitlines().count('ExecMainStatus=0') != 2 or login.splitlines().count('Result=success') != 2:
        raise ValueError('login or wallet service failed')
    for item in ('session-bus 0 wallet-service 1 kded 1', 'secret-service 1 ksecret-compat 1',
                 'wallet-enabled 1', 'network-wallet 1 open 1',
                 'ksecret-default 1', 'local-wallet-count 1'):
        if item not in after.splitlines():
            raise ValueError('missing wallet evidence: '+item)


if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] not in ('create','reopen'):
        sys.exit('usage: verify-login.py create|reopen before-profile login-report after-profile')
    try:
        check(*(Path(p).read_text() for p in sys.argv[2:]), first=sys.argv[1]=='create')
    except ValueError as error:
        sys.exit(str(error))
    print('PASS', sys.argv[1], 'PAM process, service and open default network wallet')
