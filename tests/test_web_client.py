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


if __name__=='__main__':unittest.main()
