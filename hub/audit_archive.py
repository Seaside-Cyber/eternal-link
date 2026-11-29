"""Bounded, encrypted public-room investigation archive, independent of catch-up."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import time

class PublicArchive:
    RETENTION=86400
    def __init__(self,database,key_file):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key_path=Path(key_file)
        info=key_path.stat()
        if stat.S_IMODE(info.st_mode)!=0o600 or info.st_uid!=os.getuid():raise ValueError('Archive key must be private to the hub account (0600).')
        key=key_path.read_bytes()
        if len(key)!=32:raise ValueError('Archive requires a 32-byte AES-256 key.')
        path=Path(database)
        if not path.exists():
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        if stat.S_IMODE(path.stat().st_mode)!=0o600 or path.stat().st_uid!=os.getuid():raise ValueError('Archive database must be private to the hub account (0600).')
        self.crypto=AESGCM(key);self.db=sqlite3.connect(database)
        self.db.execute('PRAGMA journal_mode=DELETE');self.db.execute('PRAGMA secure_delete=ON')
        self.db.execute('CREATE TABLE IF NOT EXISTS event(id TEXT PRIMARY KEY, created INTEGER, nonce BLOB, ciphertext BLOB)')
        self.db.execute('CREATE INDEX IF NOT EXISTS expiry ON event(created)');self.db.commit();self.purge()
    def purge(self,now=None):
        with self.db:self.db.execute('DELETE FROM event WHERE created<=?',(int(time.time() if now is None else now)-self.RETENTION,))
    def record(self,room,sender,line,now=None):
        stamp=int(time.time() if now is None else now);identity=os.urandom(16).hex();nonce=os.urandom(12)
        data=json.dumps(dict(room=room,sender=sender,line=line),ensure_ascii=True).encode()
        encrypted=self.crypto.encrypt(nonce,data,(identity+':'+str(stamp)).encode())
        with self.db:self.db.execute('INSERT INTO event VALUES(?,?,?,?)',(identity,stamp,nonce,encrypted))
        self.purge(stamp)
    def read(self,page=1,now=None):
        now=int(time.time() if now is None else now);self.purge(now);lines=[]
        for identity,stamp,nonce,cipher in self.db.execute('SELECT * FROM event WHERE created>? ORDER BY created DESC,id LIMIT 12 OFFSET ?', (now-self.RETENTION,(page-1)*12)):
            value=json.loads(self.crypto.decrypt(nonce,cipher,(identity+':'+str(stamp)).encode()))
            lines.append(time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime(stamp))+' #'+value['room']+' ['+value['sender']+'] '+value['line'])
        return '\n'.join(lines) or 'No retained public conversations.'

def purge_only(database):
    """Retention maintenance also works while an older hub release is running."""
    path=Path(database)
    if not path.exists():return
    info=path.stat()
    if info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600:raise ValueError('Private archive ownership required.')
    with sqlite3.connect(path) as db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('DELETE FROM event WHERE created<=?',(int(time.time())-86400,))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Expire encrypted public events without reading content or keys.')
    parser.add_argument('--purge',required=True)
    args=parser.parse_args();purge_only(args.purge)
