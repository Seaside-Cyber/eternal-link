"""Lab browser gateway. Loopback only; expose solely through authenticated SSH.

The gateway has no board credentials or access to the admin socket. The hub
redeems a short-lived code for the already registered, trusted caller identity.
"""
import argparse
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import select
import socket
import threading
import time

ASSETS = Path(__file__).with_name('web')


class Session:
    def __init__(self, channel, initial):
        self.channel, self.buffer = channel, initial
        self.csrf = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.started = self.active = time.monotonic()
        self.ended = False

    def poll(self):
        with self.lock:
            if not self.ended:
                for _ in range(8):
                    if not select.select([self.channel], [], [], .02)[0]:
                        break
                    try:
                        data = self.channel.recv(8192)
                    except OSError:
                        data = b''
                    if not data:
                        self.ended = True
                        self.channel.close()
                        break
                    self.buffer += data
            lines = self.buffer.split(b'\n')
            self.buffer = lines.pop()
            return [line.decode('ascii','replace') for line in lines], self.ended

    def close(self):
        with self.lock:
            self.ended = True
            self.channel.close()


class Gateway(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, hub_port):
        super().__init__(address, Browser)
        self.hub_port = hub_port
        self.sessions = {}
        self.lock = threading.Lock()
        self.last_cleanup = 0
        self.attempts = []

    def service_actions(self):
        if time.monotonic() - self.last_cleanup < 15:
            return
        self.last_cleanup = time.monotonic()
        with self.lock:
            expired = [key for key,s in self.sessions.items() if
                       self.last_cleanup-s.active > 120 or self.last_cleanup-s.started > 8*3600]
            for key in expired:
                self.sessions.pop(key).close()

    def server_close(self):
        with self.lock:
            for s in self.sessions.values():
                s.close()
            self.sessions.clear()
        super().server_close()


class Browser(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # Never log sign-in codes, cookies, chat or caller identity.
        pass

    def reply(self, status, data, kind='application/json', cookie=None):
        if isinstance(data,dict):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header('Referrer-Policy','no-referrer')
        if cookie:
            self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        host = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') != host:
            self.reply(403,{'error':'Use the authenticated loopback tunnel.'})
            return False
        if self.command == 'POST' and self.headers.get('Origin') != 'http://'+host:
            self.reply(403,{'error':'Same-origin request required.'})
            return False
        return True

    def session(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie',''))
            key = cookie['el_session'].value
        except (KeyError,ValueError,CookieError):
            key = ''
        with self.server.lock:
            session = self.server.sessions.get(key)
        if session:
            session.active = time.monotonic()
        return key,session

    def do_GET(self):
        if not self.valid_host():
            return
        asset = {'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),
                 '/app.css':('app.css','text/css; charset=utf-8')}.get(self.path)
        if asset:
            self.reply(200,(ASSETS/asset[0]).read_bytes(),asset[1])
        elif self.path == '/api/poll':
            key, session = self.session()
            if not session:
                self.reply(401,{'error':'Sign in with a new hub-issued code.'})
                return
            lines,ended = session.poll()
            self.reply(200,{'lines':lines,'ended':ended,'csrf':session.csrf})
            if ended:
                with self.server.lock:
                    self.server.sessions.pop(key,None)
        else:
            self.reply(404,{'error':'Not found.'})

    def do_POST(self):
        if not self.valid_host():
            return
        try:
            length = int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 4096:
                raise ValueError()
            self.connection.settimeout(3)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                raise ValueError()
        except (ValueError,OSError):
            self.reply(400,{'error':'Invalid request.'})
            return
        if self.path == '/api/login':
            return self.login(data)
        key, session = self.session()
        if not session or not secrets.compare_digest(str(data.get('csrf','')),session.csrf):
            self.reply(403,{'error':'Session or control token invalid.'})
            return
        if self.path == '/api/logout':
            with self.server.lock:
                self.server.sessions.pop(key,None)
            session.close()
            self.reply(200,{'ok':True},cookie='el_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
        elif self.path == '/api/send':
            line = data.get('line')
            if not isinstance(line,str) or len(line)>300 or any(ord(c)<32 or ord(c)>126 for c in line):
                self.reply(400,{'error':'Use up to 300 printable ASCII characters.'})
                return
            try:
                with session.lock:
                    session.channel.sendall(line.encode()+b'\n')
                self.reply(200,{'ok':True})
            except OSError:
                self.reply(409,{'error':'Hub connection ended. Sign in again.'})
        else:
            self.reply(404,{'error':'Not found.'})

    def login(self,data):
        code=data.get('code','')
        if not isinstance(code,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',code):
            self.reply(401,{'error':'Use a valid, unexpired hub-issued code.'})
            return
        with self.server.lock:
            now=time.monotonic()
            self.server.attempts=[t for t in self.server.attempts if now-t<60]
            if len(self.server.sessions)>=64 or len(self.server.attempts)>=20:
                self.reply(429,{'error':'Sign-in limit reached. Try again shortly.'})
                return
            self.server.attempts.append(now)
        channel=None
        try:
            channel=socket.create_connection(('127.0.0.1',self.server.hub_port),timeout=3)
            channel.sendall(json.dumps({'web_code':code}).encode()+b'\n')
            initial=b''
            while b'\n' not in initial:
                part=channel.recv(4096)
                if not part:
                    raise OSError()
                initial+=part
            if not initial.startswith(b'ETERNAL LINK |'):
                raise OSError()
            channel.settimeout(3)
            session=Session(channel,initial)
            key=secrets.token_urlsafe(32)
            old_key,old=self.session()
            with self.server.lock:
                if old:
                    self.server.sessions.pop(old_key,None)
                    old.close()
                self.server.sessions[key]=session
            self.reply(200,{'ok':True,'csrf':session.csrf},cookie=f'el_session={key}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800')
        except OSError:
            if channel:
                channel.close()
            self.reply(401,{'error':'Code expired, already used, or caller already online. Request a new code.'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8789)
    parser.add_argument('--hub-port',type=int,default=8765)
    args=parser.parse_args()
    with Gateway(('127.0.0.1',args.port),args.hub_port) as server:
        server.serve_forever()


if __name__=='__main__':
    main()
