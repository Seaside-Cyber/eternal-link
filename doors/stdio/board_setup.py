"""First-run key entry using a trusted BBS security level or local operator console."""
import getpass
import json
import os
from pathlib import Path
import stat
import sys

def configure(path,settings,fields=None,console=False):
    if settings.get('token') and not console:return settings
    authorized=console
    level=settings.get('sysop_level')
    if fields and type(level) is int and 1<=level<=255:
        try:authorized=int(fields[14].strip())>=level
        except (ValueError,IndexError):pass
    if not authorized:raise ValueError('Board key missing. Sysop must complete local --setup, or configure a trusted DOOR.SYS sysop_level.')
    info=Path(path).lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError('Board config must be owned by this service account and private (0600).')
    if not os.isatty(0):raise ValueError('An interactive terminal is required for hidden key entry.')
    print('ETERNAL LINK / BOARD SETUP\nBoard: '+settings['board']+' | Hub: '+settings['host'])
    print('Enter the board link key issued by the hub master. It stays hidden.')
    key=getpass.getpass('Board link key: ',stream=sys.stdout)
    if not 32<=len(key)<=256 or any(ord(c)<33 or ord(c)>126 for c in key):raise ValueError('Invalid key format. Request a hub-issued key.')
    settings=dict(settings,token=key);temporary=Path(str(path)+'.new')
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w') as output:json.dump(settings,output);output.flush();os.fsync(output.fileno())
        os.replace(temporary,path)
    finally:temporary.unlink(missing_ok=True)
    print('Key saved privately. The hub will validate it on connection.')
    return settings
