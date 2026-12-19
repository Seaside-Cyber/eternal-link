"""Loopback browser gateway, with optional same-origin HTTPS reverse proxy.

The gateway has no board credentials or access to the admin socket. The hub
redeems a short-lived code for the already registered, trusted caller identity.
"""
import argparse
from collections import deque
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import re
import secrets
import select
import socket
import threading
import time
from urllib.parse import urlsplit

from announcement import DEFAULT_PATH, promotion_path, read_promotion, read as read_announcement
from board_keys import GUEST_NAME_ERROR, GUEST_NAME_TAKEN, guest_name

ASSETS = Path(__file__).with_name('web')


class Session:
    def __init__(self, channel, initial, guest_ip=None):
        self.channel, self.buffer = channel, initial
        self.csrf = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.started = self.active = time.monotonic()
        self.ended = False
        self.guest_ip = guest_ip
        self.identity = self.channels = self.room = ""

    def poll(self, bootstrap=False):
        with self.lock:
            snapshot = [line for line in (self.identity, self.channels, self.room) if line] if bootstrap else []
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
            events = [line.decode('ascii', 'replace') for line in lines]
            for event in events:
                if event.startswith('CHANNELS | '):
                    self.channels = event
                    self.room = ""
                elif event.startswith('UI | '):
                    try:
                        update = json.loads(event[5:])
                    except ValueError:
                        continue
                    if update.get('type') == 'identity':
                        self.identity = event
                    elif update.get('type') == 'room':
                        self.room = event
            return snapshot + events, self.ended

    def close(self):
        with self.lock:
            self.ended = True
            self.channel.close()


class Gateway(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, hub_port, *, origin=None, mount="/", guest_secret="", announcement_file=None):
        super().__init__(address, Browser)
        self.hub_port = hub_port
        self.origin = origin or f"http://127.0.0.1:{self.server_port}"
        self.host = urlsplit(self.origin).netloc
        self.mount = mount
        self.secure = origin is not None
        self.cookie_name = "__Secure-el_session" if self.secure else "el_session"
        self.guest_secret = guest_secret
        self.announcement_file = announcement_file
        self.promotion_file = promotion_path(announcement_file)
        self.sessions = {}
        self.lock = threading.Lock()
        self.request_slots = threading.BoundedSemaphore(48)
        self.last_cleanup = 0
        self.attempts = []
        self.guest_attempts = deque()
        self.guest_pending = {}

    def process_request(self, request, address):
        if not self.request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.request_slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.request_slots.release()

    def browser_cookie(self, key="", max_age=0):
        return (f"{self.cookie_name}={key}; Path={self.mount}; HttpOnly; SameSite=Strict; "
                f"Max-Age={max_age}" + ("; Secure" if self.secure else ""))

    def service_actions(self):
        if time.monotonic() - self.last_cleanup < 15:
            return
        self.last_cleanup = time.monotonic()
        with self.lock:
            expired = [key for key,s in self.sessions.items() if
                       self.last_cleanup-s.active > 120 or self.last_cleanup-s.started > (1800 if s.guest_ip else 28800)]
            for key in expired:
                self.sessions.pop(key).close()

    def server_close(self):
        with self.lock:
            for s in self.sessions.values():
                s.close()
            self.sessions.clear()
        super().server_close()


class Browser(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(6)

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
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https://eternalbbs.com/assets/gallery/; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header('Referrer-Policy','no-referrer')
        if cookie:
            self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        if self.headers.get('Host') != self.server.host:
            self.reply(403,{'error':'Open Eternal Link from its chat page.'})
            return False
        if self.command == 'POST' and self.headers.get('Origin') != self.server.origin:
            self.reply(403,{'error':'Same-origin request required.'})
            return False
        return True

    def session(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie',''))
            key = cookie[self.server.cookie_name].value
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
        path = self.route()
        asset = {'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),
                 '/app.css':('app.css','text/css; charset=utf-8'),
                 '/manifest.webmanifest':('manifest.webmanifest','application/manifest+json'),
                 '/sw.js':('sw.js','text/javascript; charset=utf-8'),
                 '/icon-192.png':('icon-192.png','image/png'),
                 '/icon-512.png':('icon-512.png','image/png')}.get(path)
        if asset:
            self.reply(200,(ASSETS/asset[0]).read_bytes(),asset[1])
        elif path == '/api/announcement':
            self.reply(200, {'text':read_announcement(self.server.announcement_file)})
        elif path == '/api/homepage-promotion':
            self.reply(200, read_promotion(self.server.promotion_file))
        elif path == '/api/poll':
            key, session = self.session()
            if not session:
                self.reply(401,{'error':'Sign in with a new hub-issued code.'})
                return
            lines,ended = session.poll(self.headers.get('X-Eternal-View') == 'bootstrap')
            self.reply(200,{'lines':lines,'ended':ended,'csrf':session.csrf})
            if ended:
                with self.server.lock:
                    self.server.sessions.pop(key,None)
        else:
            self.reply(404,{'error':'Not found.'})

    def route(self):
        return "/" + self.path.removeprefix(self.server.mount) if self.path.startswith(self.server.mount) else None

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
        path = self.route()
        if path == '/api/login':
            return self.login(data)
        if path == '/api/guest':
            return self.guest(data)
        key, session = self.session()
        if not session or not secrets.compare_digest(str(data.get('csrf','')),session.csrf):
            self.reply(403,{'error':'Session or control token invalid.'})
            return
        if path == '/api/logout':
            with self.server.lock:
                self.server.sessions.pop(key,None)
            session.close()
            self.reply(200,{'ok':True},cookie=self.server.browser_cookie())
        elif path == '/api/send':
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
        self.connect_hub(dict(web_code=code))

    def guest(self, data):
        server = self.server
        if not server.guest_secret:
            self.reply(503, {'error':'Guest chat is unavailable right now.'})
            return
        try:
            name = guest_name(data.get("guest_name", ""))
        except ValueError as error:
            self.reply(400, {'error': str(error)})
            return
        try:
            address = str(ipaddress.ip_address(self.headers.get('X-Real-IP', '') if server.secure
                                               else self.client_address[0]))
        except ValueError:
            self.reply(403, {'error':'Guest connection could not be verified.'})
            return
        now = time.monotonic()
        with server.lock:
            while server.guest_attempts and now - server.guest_attempts[0][0] >= 60:
                server.guest_attempts.popleft()
            recent = sum(ip == address for _, ip in server.guest_attempts)
            active = sum(session.guest_ip == address for session in server.sessions.values())
            total = sum(session.guest_ip is not None for session in server.sessions.values())
            pending = server.guest_pending.get(address, 0)
            limit_reached = (recent >= 4 or len(server.guest_attempts) >= 40 or active + pending >= 2
                             or total + sum(server.guest_pending.values()) >= 32 or len(server.sessions) >= 64)
            if not limit_reached:
                server.guest_attempts.append((now, address))
                server.guest_pending[address] = pending + 1
        if limit_reached:
            self.reply(429, {'error':'Guest chat is at its connection limit. Try again shortly.'})
            return
        try:
            self.connect_hub(dict(web_guest=server.guest_secret, guest_name=name), guest_ip=address)
        finally:
            with server.lock:
                server.guest_pending[address] -= 1
                if not server.guest_pending[address]:
                    del server.guest_pending[address]

    def connect_hub(self, identity, guest_ip=None):
        channel=None
        try:
            channel=socket.create_connection(('127.0.0.1',self.server.hub_port),timeout=3)
            hello = dict(**identity, terminal_ui=True, caller_menus=True, scan_ui=True,
                         lounge_ui=True, entry_ui=True, client_type="Web chat")
            channel.sendall(json.dumps(hello).encode()+b'\n')
            initial=b''
            while b'\n' not in initial:
                part=channel.recv(4096)
                if not part:
                    raise OSError()
                initial+=part
                if len(initial) > 16384:
                    raise OSError()
            first_line = initial.split(b'\n', 1)[0]
            if guest_ip and first_line in {GUEST_NAME_ERROR.encode("ascii"), GUEST_NAME_TAKEN.encode("ascii")}:
                channel.close()
                status = 409 if first_line == GUEST_NAME_TAKEN.encode("ascii") else 400
                self.reply(status, {'error': first_line.decode("ascii")})
                return
            if first_line in {b'Network paused. Please try again later.', b'Board paused. Please try again later.'}:
                channel.close()
                self.reply(503, {'error': first_line.decode('ascii')})
                return
            if not initial.startswith(b'ETERNAL LINK |'):
                raise OSError()
            channel.settimeout(3)
            session=Session(channel,initial,guest_ip)
            key=secrets.token_urlsafe(32)
            old_key,old=self.session()
            with self.server.lock:
                if old:
                    self.server.sessions.pop(old_key,None)
                    old.close()
                self.server.sessions[key]=session
            self.reply(200,{'ok':True,'csrf':session.csrf},cookie=self.server.browser_cookie(key, 1800 if guest_ip else 28800))
        except OSError:
            if channel:
                channel.close()
            if guest_ip:
                self.reply(503, {'error':'Guest chat is unavailable right now.'})
            else:
                self.reply(401,{'error':'Use a fresh code, or leave the BBS chat door and try again.'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8790)
    parser.add_argument('--hub-port',type=int,default=8765)
    parser.add_argument('--origin',help='Public HTTPS origin for same-origin checks and secure cookies')
    parser.add_argument('--mount',default='/')
    parser.add_argument('--guest-secret-file', type=Path)
    parser.add_argument('--announcement-file', type=Path, default=DEFAULT_PATH)
    args=parser.parse_args()
    if args.origin and not re.fullmatch(r'https://[a-z0-9.-]+(?::[0-9]+)?',args.origin):
        parser.error('Use an HTTPS origin without a path or trailing slash.')
    if not re.fullmatch(r'/(?:[a-z0-9-]+/)*', args.mount):
        parser.error('Use a slash-delimited mount path ending in /.')
    secret = args.guest_secret_file.read_text(encoding='ascii').strip() if args.guest_secret_file else ""
    if args.guest_secret_file and not re.fullmatch(r'[a-f0-9]{64}', secret):
        parser.error('Invalid guest admission configuration.')
    with Gateway(('127.0.0.1',args.port),args.hub_port,origin=args.origin,mount=args.mount,guest_secret=secret,
                 announcement_file=args.announcement_file) as server:
        server.serve_forever()


if __name__=='__main__':
    main()
