import asyncio
from http.cookiejar import CookieJar
import json,threading,unittest,urllib.request,urllib.error
import test_hub_protocol as base
from web_client import Gateway


class BrowserGatewayTests(unittest.IsolatedAsyncioTestCase):
    connect=base.ProtocolTests.connect
    until=base.ProtocolTests.until

    async def asyncSetUp(self):
        await base.ProtocolTests.asyncSetUp(self)
        self.gateway=Gateway(('127.0.0.1',0),self.port)
        self.thread=threading.Thread(target=self.gateway.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.gateway.server_port)
        self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        r,w=await self.connect('sync-lab',user='alice',alias='TrustedCaller')
        await self.until(r,b'ETERNAL LINK');w.close();await w.wait_closed();await asyncio.sleep(.05)

    async def asyncTearDown(self):
        await asyncio.to_thread(self.gateway.shutdown);self.gateway.server_close();self.thread.join()
        await base.ProtocolTests.asyncTearDown(self)

    def invite(self):
        return self.hub.admin('web-invite sync-lab/alice').split()[-1]

    async def request(self,path,data=None,headers=None,opener=None):
        def run():
            h={'Origin':self.url,**(headers or {})}
            request=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers=h)
            try:
                with (opener or self.opener).open(request,timeout=4) as response:
                    raw=response.read();return response.status,raw,response.headers
            except urllib.error.HTTPError as e:
                result=e.code,e.read(),e.headers;e.close();return result
        return await asyncio.to_thread(run)

    async def test_code_identity_csrf_duplicate_logout_and_replay(self):
        code=self.invite()
        status,raw,headers=await self.request('/api/login',{'code':code,'board':'spoof','user':'root','sysop':True})
        self.assertEqual(status,200);csrf=json.loads(raw)['csrf']
        self.assertIn('HttpOnly',headers['Set-Cookie']);self.assertIn('SameSite=Strict',headers['Set-Cookie'])
        await asyncio.sleep(.05)
        status,raw,_=await self.request('/api/poll');body=json.loads(raw)
        self.assertTrue(any('TrustedCaller@sync-lab' in s for s in body['lines']))
        self.assertIn('sync-lab/alice',self.hub.online);self.assertNotIn('spoof/root',self.hub.online)
        self.assertFalse(self.hub.community.operator(self.hub.online['sync-lab/alice'],{}))
        status,_,_=await self.request('/api/send',{'csrf':'wrong','line':'/who'});self.assertEqual(status,403)
        status,_,_=await self.request('/api/send',{'csrf':csrf,'line':'/who'},headers={'Origin':'http://evil.invalid'});self.assertEqual(status,403)
        status,_,_=await self.request('/api/send',{'csrf':csrf,'line':'hello\n/pm other secret'});self.assertEqual(status,400)
        status,_,_=await self.request('/api/send',{'csrf':csrf,'line':'browser chat'});self.assertEqual(status,200)
        second=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        status,_,_=await self.request('/api/login',{'code':self.invite()},opener=second);self.assertEqual(status,401)
        self.assertIn('sync-lab/alice',self.hub.online)
        status,_,_=await self.request('/api/logout',{'csrf':csrf});self.assertEqual(status,200)
        await asyncio.sleep(.05);self.assertNotIn('sync-lab/alice',self.hub.online)
        status,_,_=await self.request('/api/login',{'code':code});self.assertEqual(status,401)

    async def test_banners_use_separate_public_files(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from announcement import save, save_promotion, promotion_path
        with TemporaryDirectory() as directory:
            path = Path(directory)/"chat-announcement.txt"
            self.gateway.announcement_file = path
            self.gateway.promotion_file = promotion_path(path)
            save(path, "Chat only")
            status, raw, _ = await self.request('/api/homepage-promotion')
            self.assertEqual((status,json.loads(raw)), (200,{"text":"", "channel":""}))
            save_promotion(self.gateway.promotion_file, "Homepage only", "ansi")
            status, raw, _ = await self.request('/api/homepage-promotion')
            self.assertEqual((status,json.loads(raw)), (200,{"text":"Homepage only", "channel":"ansi"}))
            status, raw, _ = await self.request('/api/announcement')
            self.assertEqual((status,json.loads(raw)), (200,{"text":"Chat only"}))

    async def test_expiry_host_unauthenticated_and_assets(self):
        code=self.invite()
        self.assertNotIn(code,str(self.hub.stats.execute('SELECT * FROM web_invite').fetchall()))
        with self.hub.stats:self.hub.stats.execute('UPDATE web_invite SET expires=0')
        status,_,_=await self.request('/api/login',{'code':code});self.assertEqual(status,401)
        status,_,_=await self.request('/api/poll');self.assertEqual(status,401)
        status,_,_=await self.request('/',headers={'Host':'evil.invalid'});self.assertEqual(status,403)
        for path in ('/','/app.js','/app.css'):
            status,raw,headers=await self.request(path)
            self.assertEqual(status,200);self.assertTrue(raw)
            for secret in self.tokens.values():self.assertNotIn(secret.encode(),raw)
            self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])

    async def test_caller_issued_code_cross_board_chat_and_pm_isolation(self):
        door, terminal = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(terminal)
        terminal.write(json.dumps(dict(board='sync-lab', token=self.tokens['sync-lab'],
                                       user='alice', alias='Browser Caller', terminal_ui=True)).encode() + b'\n')
        await terminal.drain()
        await self.until(door, b'ETERNAL LINK')
        terminal.write(b'/web\n')
        await terminal.drain()
        await self.until(door, b'WEB CHAT |')
        code = (await asyncio.wait_for(door.readline(), 2)).decode().strip()
        self.assertEqual(len(code), 43)
        denied, _, _ = await self.request('/api/login', {'code': code})
        self.assertEqual(denied, 401)
        terminal.write(b'/quit\n')
        await terminal.drain()
        await asyncio.wait_for(door.read(), 2)

        status, raw, _ = await self.request('/api/login', {'code': code})
        self.assertEqual(status, 200)
        csrf = json.loads(raw)['csrf']
        mystic, remote = await self.connect('mystic-lab', user='remote', alias='Remote Caller')
        await self.until(mystic, b'ETERNAL LINK')
        major, _ = await self.connect('v10-lab', user='observer', alias='Observer')
        await self.until(major, b'ETERNAL LINK')
        await self.request('/api/send', {'csrf':csrf, 'line':'hello from the browser'})
        await self.until(mystic, b'<Browser Caller@sync-lab> hello from the browser')
        await self.until(major, b'<Browser Caller@sync-lab> hello from the browser')
        remote.write(b'hello from Mystic\n/pm sync-lab/alice private browser check\n')
        await remote.drain()
        await self.until(major, b'hello from Mystic')
        await asyncio.sleep(.05)
        _, raw, _ = await self.request('/api/poll')
        lines = json.loads(raw)['lines']
        self.assertTrue(any('<Remote Caller@mystic-lab> hello from Mystic' in s for s in lines))
        self.assertTrue(any('"type": "pm"' in s and 'private browser check' in s for s in lines))
        self.assertTrue(any('"type": "identity"' in s and 'sync-lab/alice' in s for s in lines))
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(major.readline(), .15)
        _, raw, _ = await self.request('/api/poll', headers={'X-Eternal-View':'bootstrap'})
        lines = json.loads(raw)['lines']
        self.assertTrue(any('"type": "identity"' in s for s in lines))
        self.assertFalse(any('private browser check' in s for s in lines))
        replay, _, _ = await self.request('/api/login', {'code': code})
        self.assertEqual(replay, 401)

    async def test_guest_public_chat_cannot_reach_irc_or_private_destinations(self):
        self.hub.web_guest_secret = self.gateway.guest_secret = 'ab' * 32
        response, forged = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(forged)
        forged.write(b'{"web_guest":"unknown","board":"sync-lab","user":"alice"}\n')
        await forged.drain()
        self.assertIn(b'Web sign-in failed', await response.readline())

        status, body, _ = await self.request('/api/guest', {'handle':'Administrator','staff':True})
        self.assertEqual(status, 200)
        csrf = json.loads(body)['csrf']
        outsider, _ = await self.connect('v10-lab', user='observer', alias='Observer')
        await self.until(outsider, b'ETERNAL LINK')
        await self.request('/api/send', {'csrf':csrf, 'line':'public hello from a guest'})
        await self.until(outsider, b'public hello from a guest')
        guest = next(peer for peer in self.hub.online.values() if getattr(peer, 'web_guest', False))
        self.assertTrue(guest.name.startswith('Guest-'))
        self.assertFalse(self.hub.community.operator(guest, {}))
        self.assertFalse(self.hub.stats.execute('SELECT 1 FROM caller_profile WHERE id=?', (guest.id,)).fetchone())
        for line in ('/join irc', '/create private hidden-test', '/pm v10-lab/observer secret', '/web'):
            await self.request('/api/send', {'csrf':csrf, 'line':line})
        _, body, _ = await self.request('/api/poll')
        lines = json.loads(body)['lines']
        self.assertTrue(any('That room is unavailable' in line for line in lines))
        self.assertEqual(sum('Sign in with your BBS account' in line for line in lines), 3)
        self.assertEqual(guest.rooms, {'lobby'})
        self.assertFalse(self.hub.private)

    async def test_optional_guest_name_and_collision(self):
        self.hub.web_guest_secret = self.gateway.guest_secret = 'ab' * 32
        for name in ('Guest@sync-lab', 'bad\nname', 'a' * 25, None):
            status, _, _ = await self.request('/api/guest', {'guest_name': name})
            self.assertEqual(status, 400)

        # The hub checks the name even when a trusted gateway sends the handshake directly.
        reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(writer)
        writer.write(json.dumps({'web_guest': self.hub.web_guest_secret,
                                 'guest_name': 'bad@name'}).encode() + b'\n')
        await writer.drain()
        self.assertIn(b'Use 1-24', await asyncio.wait_for(reader.readline(), 2))

        status, body, _ = await self.request('/api/guest', {'guest_name': '  Retro Caller  '})
        self.assertEqual(status, 200)
        csrf = json.loads(body)['csrf']
        guest = next(peer for peer in self.hub.online.values() if peer.web_guest)
        self.assertEqual(guest.name, 'Retro Caller@web-guest')
        self.assertFalse(self.hub.community.operator(guest, {}))
        self.assertFalse(self.hub.stats.execute('SELECT 1 FROM caller_profile WHERE id=?', (guest.id,)).fetchone())
        _, raw, _ = await self.request('/api/poll')
        self.assertTrue(any('Retro Caller@web-guest' in line and '"guest": true' in line
                            for line in json.loads(raw)['lines']))

        remote, _ = await self.connect('mystic-lab', user='remote', alias='Observer')
        await self.until(remote, b'ETERNAL LINK')
        await self.request('/api/send', {'csrf': csrf, 'line': 'hello from Retro Caller'})
        await self.until(remote, b'<Retro Caller@web-guest> hello from Retro Caller')
        second = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        status, body, _ = await self.request('/api/guest', {'guest_name': 'retro caller'}, opener=second)
        self.assertEqual(status, 409)
        self.assertIn('already in use', json.loads(body)['error'])

        await self.request('/api/logout', {'csrf': csrf})
        for _ in range(20):
            if guest.id not in self.hub.online:
                break
            await asyncio.sleep(.05)
        status, body, _ = await self.request('/api/guest', {'guest_name': 'Retro Caller'}, opener=second)
        self.assertEqual(status, 200)
        new_guest = next(peer for peer in self.hub.online.values() if peer.web_guest)
        self.assertNotEqual(new_guest.id, guest.id)
        await self.request('/api/logout', {'csrf': json.loads(body)['csrf']}, opener=second)
        status, body, _ = await self.request('/api/guest', {'guest_name': '  '})
        self.assertEqual(status, 200)
        await asyncio.sleep(.05)
        self.assertTrue(any(peer.name.startswith('Guest-') for peer in self.hub.online.values()))
        await self.request('/api/logout', {'csrf': json.loads(body)['csrf']})


if __name__=='__main__':unittest.main()
