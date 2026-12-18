import asyncio
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import tempfile
from threading import Thread
import unittest
from unittest.mock import AsyncMock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import test_hub_protocol as base
from enrollment import CLAIM_TTL, Enrollment
from enrollment_web import EnrollmentPage


class EnrollmentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.ProtocolTests.asyncSetUp(self)
        self.now = 100000
        self.hub.enrollment = Enrollment(self.hub, b"disposable-test-secret-only" * 2,
                                         "https://link.example.net", "link.example.net", 8765,
                                         "sysop@example.net", lambda: self.now)
        self.hub.enrollment_mail = AsyncMock(return_value=True)
        self.tmp = tempfile.TemporaryDirectory()
        socket_path = str(Path(self.tmp.name) / "enrollment.sock")
        self.gateway = await asyncio.start_unix_server(self.hub.enrollment_connect, socket_path)
        self.web = ThreadingHTTPServer(("127.0.0.1", 0), EnrollmentPage)
        self.web.socket_path = socket_path
        self.web.origin = "https://link.example.net"
        self.web_thread = Thread(target=self.web.serve_forever, daemon=True)
        self.web_thread.start()

    async def asyncTearDown(self):
        await asyncio.to_thread(self.web.shutdown)
        self.web.server_close()
        self.web_thread.join()
        self.gateway.close()
        await self.gateway.wait_closed()
        self.tmp.cleanup()
        await base.ProtocolTests.asyncTearDown(self)

    async def web_request(self, path, values=None, origin="https://link.example.net"):
        def fetch():
            url = f"http://127.0.0.1:{self.web.server_port}/enroll/{path}"
            request = Request(url, urlencode(values).encode() if values is not None else None,
                              {"Origin": origin})
            try:
                with urlopen(request, timeout=3) as response:
                    return response.status, response.read().decode(), response.headers
            except HTTPError as response:
                with response:
                    return response.code, response.read().decode(), response.headers
        return await asyncio.to_thread(fetch)

    def last_mail(self):
        message = self.hub.enrollment_mail.call_args.args[0]
        token = re.search(r"#code=([A-Za-z0-9_-]{43})", message.get_content())[1]
        return message.get_content(), token

    async def request_board(self, verify=True):
        status, _, headers = await self.web_request("")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Referrer-Policy"], "same-origin")
        fields = dict(name="Disposable Board", platform="Mystic", os="Linux",
                      host="bbs.example.net", port="2323", email="sysop@example.net")
        status, _, _ = await self.web_request("", fields)
        self.assertEqual(status, 200)
        self.assertEqual(self.hub.enrollment.queue(), "No verified requests.")
        _, verification = self.last_mail()
        if not verify:
            return verification
        self.assertEqual((await self.web_request("verify"))[0], 200)
        self.assertEqual(self.hub.enrollment.queue(), "No verified requests.")
        self.assertEqual((await self.web_request("verify", {"code": verification}, origin="https://other.example.net"))[0], 403)
        status, body, _ = await self.web_request("verify", {"code": verification})
        self.assertEqual(status, 200)
        self.assertIn("Your board is registered", body)
        self.assertEqual((await self.web_request("verify", {"code": verification}))[0], 410)
        self.assertEqual(self.hub.enrollment.queue(), "No verified requests.")

    async def authenticate(self, board, key, valid):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.writers.append(writer)
        hello = dict(board=board, token=key, user="enrollment-test", alias="Test Sysop")
        writer.write(json.dumps(hello).encode() + b"\n")
        await writer.drain()
        expected = b"ETERNAL LINK" if valid else b"Board authentication failed"
        self.assertIn(expected, await asyncio.wait_for(reader.readline(), 2))
        return reader, writer

    async def test_request_verify_automatically_claim_rotate_and_revoke(self):
        await self.request_board()
        self.assertTrue(self.hub.board_enabled("disposable-board"))
        mail, claim = self.last_mail()
        self.assertEqual((await self.web_request("retrieve"))[0], 200)
        responses = await asyncio.gather(*(self.web_request("retrieve", {"code": claim}) for _ in range(2)))
        self.assertEqual(sorted(r[0] for r in responses), [200, 410])
        _, body, headers = next(r for r in responses if r[0] == 200)
        key = re.search(r"Board key  ([a-f0-9]{64})", body)[1]
        self.assertNotIn(key, mail)
        self.assertIn("link.example.net", body)
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertIsNone(self.hub.stats.execute("SELECT claim FROM enrollment").fetchone()[0])
        reader, _ = await self.authenticate("disposable-board", key, valid=True)
        await self.hub.enrollment_admin("enrollment-rotate", "disposable-board")
        self.assertIn(b"Board authorization changed", await asyncio.wait_for(reader.read(), 2))
        _, replacement = self.last_mail()
        self.assertNotEqual(replacement, claim)
        await self.authenticate("disposable-board", key, valid=False)
        status, body, _ = await self.web_request("retrieve", {"code": replacement})
        self.assertEqual(status, 200)
        new_key = re.search(r"Board key  ([a-f0-9]{64})", body)[1]
        await self.authenticate("disposable-board", new_key, valid=True)
        self.hub.board_key_admin("board-revoke", "disposable-board")
        await self.authenticate("disposable-board", new_key, valid=False)

    async def test_claim_expiry_and_revocation_before_retrieval(self):
        await self.request_board()
        _, claim = self.last_mail()
        self.now += CLAIM_TTL
        self.assertEqual((await self.web_request("retrieve", {"code": claim}))[0], 410)
        await self.hub.enrollment_admin("enrollment-rotate", "disposable-board")
        _, claim = self.last_mail()
        self.hub.board_key_admin("board-revoke", "disposable-board")
        self.assertEqual((await self.web_request("retrieve", {"code": claim}))[0], 410)

    async def test_failed_claim_email_can_retry_same_link_and_board(self):
        code = await self.request_board(verify=False)
        self.hub.enrollment_mail.return_value = False
        status, _, _ = await self.web_request("verify", {"code": code})
        self.assertEqual(status, 503)
        _, first_claim = self.last_mail()
        self.assertTrue(self.hub.board_enabled("disposable-board"))
        self.hub.enrollment_mail.return_value = True
        status, _, _ = await self.web_request("verify", {"code": code})
        self.assertEqual(status, 200)
        _, retried_claim = self.last_mail()
        self.assertEqual(first_claim, retried_claim)
        self.assertEqual(self.hub.stats.execute(
            "SELECT count(*) FROM enrollment WHERE board IS NOT NULL").fetchone()[0], 1)
        self.assertEqual((await self.web_request("verify", {"code": code}))[0], 410)
        self.assertEqual((await self.web_request("retrieve", {"code": retried_claim}))[0], 200)

    async def test_concurrent_verification_only_sends_one_claim_email(self):
        code = await self.request_board(verify=False)
        started, deliver = asyncio.Event(), asyncio.Event()

        async def send_mail(message):
            started.set()
            await deliver.wait()
            return True

        self.hub.enrollment_mail.side_effect = send_mail
        before = self.hub.enrollment_mail.call_count
        first = asyncio.create_task(self.web_request("verify", {"code": code}))
        await asyncio.wait_for(started.wait(), 2)
        try:
            self.assertEqual((await self.web_request("verify", {"code": code}))[0], 503)
        finally:
            deliver.set()
        self.assertEqual((await first)[0], 200)
        self.assertEqual(self.hub.enrollment_mail.call_count, before + 1)
        self.assertEqual((await self.web_request("verify", {"code": code}))[0], 410)
