import asyncio
import base64
from http.cookiejar import CookieJar
from http.server import HTTPServer
import json
from pathlib import Path
import re
import tempfile
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
import unittest
from unittest.mock import AsyncMock

import test_hub_protocol as base
from admin_web import Dashboard, configure
from enrollment import Enrollment
from relay_config import Route, read as read_relay, save as save_relay

PASSWORD = "lab-only-portal-test-password"


class AdminWebTests(unittest.IsolatedAsyncioTestCase):
    connect = base.ProtocolTests.connect
    until = base.ProtocolTests.until

    async def asyncSetUp(self):
        await base.ProtocolTests.asyncSetUp(self)
        self.temp = tempfile.TemporaryDirectory()
        directory = Path(self.temp.name)
        self.hub.stats.close()
        database = directory / "hub.sqlite"
        self.hub = base.module.Hub(self.tokens, database)
        self.server.close()
        await self.server.wait_closed()
        self.server = await asyncio.start_server(self.hub.connect, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.hub.enrollment = Enrollment(self.hub, b"x" * 32, "https://link.example.net", "link.example.net",
                                         8765, "sysop@example.net")
        self.hub.enrollment_mail = AsyncMock(return_value=True)
        path = str(directory / "admin.sock")
        self.admin_server = await asyncio.start_unix_server(self.hub.admin_connect, path)
        self.web = HTTPServer(("127.0.0.1", 0), Dashboard)
        self.ledger = directory / "operations.sqlite"
        configure(self.web, path, database, self.ledger, PASSWORD)
        self.thread = threading.Thread(target=self.web.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.web.server_port}"
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    async def asyncTearDown(self):
        await asyncio.to_thread(self.web.shutdown)
        self.web.server_close()
        self.thread.join()
        self.admin_server.close()
        await self.admin_server.wait_closed()
        await base.ProtocolTests.asyncTearDown(self)
        self.temp.cleanup()

    async def request(self, path="/", data=None, headers=None):
        def run():
            values = dict(Origin=self.url, **{}) if data is not None else {}
            values.update(headers or {})
            request = Request(self.url+path, data=urlencode(data).encode() if data is not None else None, headers=values)
            try:
                with self.opener.open(request, timeout=6) as response:
                    return response.status, response.read().decode()
            except HTTPError as error:
                with error:
                    return error.code, error.read().decode()
        return await asyncio.to_thread(run)

    async def login(self):
        status, page = await self.request("/login", {"csrf": self.web.login_csrf, "password": PASSWORD})
        self.assertEqual(status, 200)
        self.assertIn("Board enrollment", page)
        return re.search(r'name="csrf" value="([^"]+)"', page)[1]

    async def make_action(self, operation, target, csrf, **extra):
        status, page = await self.request("/action?" + urlencode({"op": operation, "target": target}))
        self.assertEqual(status, 200)
        confirmation = re.search(r'name="confirmation" value="([^"]+)"', page)[1]
        return dict(op=operation, target=target, csrf=csrf, confirmation=confirmation, **extra)

    async def test_login_panels_admin_roles_mute_kick_and_logout(self):
        reader, _ = await self.connect("sync-lab")
        await self.until(reader, b"ETERNAL LINK")
        status, body = await self.request()
        self.assertIn("Hub-master password", body)
        self.assertNotIn("Connected callers", body)
        status, _ = await self.request("/login", {"csrf": "wrong", "password": PASSWORD})
        self.assertEqual(status, 403)
        csrf = await self.login()
        _, body = await self.request()
        self.assertIn("Connected callers", body)
        self.assertIn("IRC relay", body)
        self.assertIn("LabCaller@sync-lab", body)
        self.assertNotIn(self.tokens["sync-lab"], body)

        async def action(operation, **extra):
            fields = await self.make_action(operation, "sync-lab/42", csrf, **extra)
            self.assertEqual((await self.request("/action", fields))[0], 200)
            self.assertEqual((await self.request("/action", fields))[0], 409)

        await action("board-role", role="sysop")
        self.assertIn("Board Sysop", self.hub.community.badges("sync-lab/42"))
        await action("mod")
        self.assertTrue(self.hub.community.operator(self.hub.online["sync-lab/42"], {}))
        await action("unmod")
        await action("mute")
        self.assertIn("sync-lab/42", self.hub.muted)
        await action("unmute")
        fields = await self.make_action("kick", "sync-lab/42", csrf)
        self.assertEqual((await self.request("/action", {**fields, "csrf": "wrong"}))[0], 403)
        self.assertEqual((await self.request("/action", fields, {"Origin": "https://other.invalid"}))[0], 403)
        self.assertIn("sync-lab/42", self.hub.online)
        await action("kick")
        await asyncio.sleep(.05)
        self.assertNotIn("sync-lab/42", self.hub.online)
        await self.request("/logout", {"csrf": csrf})
        self.assertIn("Hub-master password", (await self.request())[1])

    async def test_announcement_is_authenticated_plain_text_and_can_be_cleared(self):
        path = self.web.announcement_file
        form = dict(op="save", message="Merry Christmas <everyone>")
        self.assertEqual((await self.request("/announcement", form))[0], 401)
        csrf = await self.login()
        self.assertEqual((await self.request("/announcement", {**form,"csrf":"bad"}))[0], 403)
        status, page = await self.request("/announcement", {**form,"csrf":csrf})
        self.assertEqual(status, 200)
        self.assertIn("Merry Christmas &lt;everyone&gt;", page)
        self.assertEqual(path.read_text(), form["message"])
        self.assertEqual((await self.request("/announcement", {**form,"message":"two\nlines","csrf":csrf}))[0], 400)
        self.assertEqual((await self.request("/announcement", dict(op="clear",csrf=csrf)))[0], 200)
        self.assertEqual(path.read_text(), "")

    async def test_homepage_promotion_is_independent_and_only_allows_public_channels(self):
        from announcement import read_promotion
        csrf = await self.login()
        chat = dict(csrf=csrf, op="save", target="chat", message="In-chat message")
        home = dict(csrf=csrf, op="save", target="homepage", message="Visit our retro room", channel="retro")
        self.assertEqual((await self.request("/announcement", chat))[0], 200)
        self.assertEqual((await self.request("/announcement", {**home,"csrf":"bad"}))[0], 403)
        status, page = await self.request("/announcement", home)
        self.assertEqual(status, 200)
        self.assertIn("Homepage promotion saved.", page)
        self.assertEqual(self.web.announcement_file.read_text(), chat["message"])
        self.assertEqual(read_promotion(self.web.promotion_file), {"text":home["message"], "channel":"retro"})
        self.assertEqual((await self.request("/announcement", {**home,"channel":"private-room"}))[0], 400)
        self.assertEqual((await self.request("/announcement", {**home,"channel":"irc"}))[0], 400)
        self.assertEqual((await self.request("/announcement", {**home,"op":"clear"}))[0], 200)
        self.assertEqual(read_promotion(self.web.promotion_file), {"text":"", "channel":""})
        self.assertEqual(self.web.announcement_file.read_text(), chat["message"])
        await self.request("/announcement", home)
        await self.request("/announcement", {**chat,"op":"clear"})
        self.assertEqual(read_promotion(self.web.promotion_file), {"text":home["message"], "channel":"retro"})

    async def test_network_pause_requires_confirmation_and_log_is_private(self):
        self.assertIn("Hub-master password", (await self.request("/network"))[1])
        csrf = await self.login()
        fields = await self.make_action("pause-link", "@network", csrf, minutes="10")
        status, _ = await self.request("/action", {**fields, "target": "sync-lab"})
        self.assertEqual(status, 409)
        status, result = await self.request("/action", fields)
        self.assertEqual(status, 200)
        self.assertIn("Paused the network for 10 minute", result)
        self.assertEqual((await self.request("/action", fields))[0], 409)
        _, page = await self.request("/network?board=%40network")
        self.assertIn("Paused for 10 minute", page)
        self.assertNotIn(self.tokens["sync-lab"], page)

    async def test_relay_settings_require_operator_session_and_control_token(self):
        path = self.ledger.with_name("irc-relay.json")
        original = Route.parse("irc", "irc.example.net", 6697, "#original", "RelayOriginal")
        save_relay(path, True, [original])
        self.web.relay_file = path
        self.assertIn("Hub-master password", (await self.request("/relay"))[1])
        csrf = await self.login()
        form = dict(csrf=csrf, op="save", room="majormud", host="irc.example.org",
                    port="6697", channel="#mud", nick="MudRelay")
        self.assertEqual((await self.request("/relay", {**form, "csrf": "wrong"}))[0], 403)
        self.assertEqual((await self.request("/relay", form, {"Origin": "https://other.invalid"}))[0], 403)
        self.assertEqual(read_relay(path), (True, [original]))
        self.assertEqual((await self.request("/relay", {**form, "room": "staff"}))[0], 400)
        self.assertEqual((await self.request("/relay", form))[0], 200)
        enabled, routes = read_relay(path)
        self.assertTrue(enabled)
        self.assertEqual([route.room for route in routes], ["irc", "majormud"])
        self.assertIn('value="#mud"', (await self.request("/relay?room=majormud"))[1])
        self.assertIn("Save IRC route", (await self.request("/"))[1])
        self.assertEqual((await self.request("/relay", dict(csrf=csrf, op="disable")))[0], 200)
        self.assertEqual(read_relay(path), (False, routes))

    async def test_enrollment_reports_and_launcher(self):
        auth = "Basic " + base64.b64encode(("hubmaster:" + PASSWORD).encode()).decode()
        status, body = await self.request("/launch", {}, {"Authorization": auth})
        self.assertEqual(status, 200)
        ticket = json.loads(body)["ticket"]
        _, page = await self.request("/claim", {"ticket": ticket})
        csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
        self.assertEqual((await self.request("/claim", {"ticket": ticket}))[0], 401)
        msg = self.hub.enrollment.request(dict(name="Mystic <Test>", platform="Mystic", os="Windows",
                                               host="test.example.net", port="2323", email="operator@example.net"))
        code = re.search(r"#code=([A-Za-z0-9_-]{43})", msg.get_content())[1]
        # Existing requests from the old manual enrollment flow can still be recovered.
        with self.hub.stats:
            self.hub.stats.execute("UPDATE enrollment SET verified=?, verify=NULL WHERE name=?",
                                   (int(self.hub.enrollment.clock()), "Mystic <Test>"))
        request_id = self.hub.enrollment.queue().split(" | ", 1)[0]
        with self.hub.stats:
            self.hub.stats.execute("INSERT INTO harassment_report(caller,target,reason) VALUES(?,?,?)",
                                   ("sync-lab/42", "v10-lab/42", "<private input>"))
        _, page = await self.request()
        self.assertIn("Mystic &lt;Test&gt;", page)
        self.assertIn("&lt;private input&gt;", page)
        self.assertNotIn(code, page)
        for operation, target in (("enrollment-approve", request_id), ("report-review", "1")):
            fields = await self.make_action(operation, target, csrf)
            self.assertEqual((await self.request("/action", fields))[0], 200)
        self.hub.enrollment_mail.assert_awaited_once()
        _, page = await self.request()
        self.assertIn("mystic-test", page)
        self.assertIn(">Reviewed<", page)
        self.assertIn("Portal action log", page)
        self.assertNotIn("https://link.example.net/enroll/retrieve#", page)
