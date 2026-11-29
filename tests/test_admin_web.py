import asyncio,base64
from http.cookiejar import CookieJar
from http.server import HTTPServer
import re,secrets,tempfile,threading,unittest,urllib.request,urllib.error,urllib.parse
from pathlib import Path
import test_hub_protocol as base
from admin_web import Dashboard


class AdminWebTests(unittest.IsolatedAsyncioTestCase):
    connect=base.ProtocolTests.connect
    until=base.ProtocolTests.until

    async def asyncSetUp(self):
        await base.ProtocolTests.asyncSetUp(self)
        self.temp=tempfile.TemporaryDirectory()
        path=str(Path(self.temp.name)/'admin.sock')
        self.admin_server=await asyncio.start_unix_server(self.hub.admin_connect,path)
        self.web=HTTPServer(('127.0.0.1',0),Dashboard)
        self.web.socket_path=path;self.web.authorization=b'Basic '+base64.b64encode(b'hubmaster:lab-only-test-password')
        self.web.csrf=secrets.token_urlsafe(32);self.web.sessions={};self.web.login_attempts=[]
        self.thread=threading.Thread(target=self.web.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.web.server_port)
        self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    async def asyncTearDown(self):
        await asyncio.to_thread(self.web.shutdown);self.web.server_close();self.thread.join()
        self.admin_server.close();await self.admin_server.wait_closed();self.temp.cleanup()
        await base.ProtocolTests.asyncTearDown(self)

    async def request(self,path='/',data=None):
        def run():
            request=urllib.request.Request(self.url+path,data=urllib.parse.urlencode(data).encode() if data is not None else None)
            try:
                with self.opener.open(request,timeout=4) as response:return response.status,response.read().decode()
            except urllib.error.HTTPError as e:
                result=e.code,e.read().decode();e.close();return result
        return await asyncio.to_thread(run)

    async def test_login_panels_admin_roles_mute_kick_and_logout(self):
        r,w=await self.connect('sync-lab');await self.until(r,b'ETERNAL LINK')
        status,body=await self.request();self.assertIn('Hub-master password',body);self.assertNotIn('Boards and traffic',body)
        status,_=await self.request('/login',{'csrf':'wrong','password':'lab-only-test-password'});self.assertEqual(status,403)
        status,body=await self.request('/login',{'csrf':self.web.csrf,'password':'lab-only-test-password'});self.assertEqual(status,200)
        status,body=await self.request();self.assertIn('Connected callers',body);self.assertIn('IRC relay',body)
        async def action(command,**extra):return await self.request(data={'csrf':self.web.csrf,'command':command,'target':'sync-lab/42',**extra})
        await action('board-role',role='sysop');self.assertIn('Board Sysop',self.hub.community.badges('sync-lab/42'))
        await action('mod');self.assertTrue(self.hub.community.operator(self.hub.online['sync-lab/42'],{}))
        await action('unmod');self.assertFalse(self.hub.community.operator(self.hub.online['sync-lab/42'],{}))
        await action('mute');self.assertIn('sync-lab/42',self.hub.muted)
        await action('unmute');self.assertNotIn('sync-lab/42',self.hub.muted)
        status,body=await action('web-invite');self.assertIn('Single-use web sign-in code',body)
        status,_=await self.request(data={'csrf':'wrong','command':'kick','target':'sync-lab/42'});self.assertEqual(status,403)
        self.assertIn('sync-lab/42',self.hub.online)
        await action('kick');await asyncio.sleep(.05);self.assertNotIn('sync-lab/42',self.hub.online)
        await self.request('/logout',{'csrf':self.web.csrf})
        status,body=await self.request();self.assertIn('Hub-master password',body)


if __name__=='__main__':unittest.main()
