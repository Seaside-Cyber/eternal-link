"""Real loopback TCP protocol checks, not BBS menu/caller acceptance.

ELINK_HUB_SOURCE may point to an inspected deployed hub source snapshot.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import unittest
import sys

SOURCE = Path(os.environ.get("ELINK_HUB_SOURCE", Path(__file__).parents[1] / "hub/hub.py"))
sys.path.insert(0,str(SOURCE.parent))
spec = importlib.util.spec_from_file_location("hub_under_test", SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tokens = {"v10-lab": "a" * 64, "sync-lab": "b" * 64, "mystic-lab": "c" * 64}
        self.hub = module.Hub(self.tokens)
        self.server = await asyncio.start_server(self.hub.connect, "127.0.0.1", 0, limit=2048)
        self.port = self.server.sockets[0].getsockname()[1]
        self.writers = []

    async def asyncTearDown(self):
        for writer in self.writers:
            writer.close()
            await writer.wait_closed()
        for _ in range(50):
            if not self.hub.online:
                break
            await asyncio.sleep(.01)
        self.server.close()
        await self.server.wait_closed()
        if hasattr(self.hub, "stats"):
            self.hub.stats.close()

    async def connect(self, board, user="42", alias="LabCaller", token=None):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.writers.append(writer)
        hello = dict(board=board, token=token or self.tokens[board], user=user, alias=alias)
        writer.write(json.dumps(hello).encode("ascii") + b"\n")
        await writer.drain()
        return reader, writer

    async def until(self, reader, expected):
        async with asyncio.timeout(2):
            while line := await reader.readline():
                if expected in line:
                    return line
        self.fail(f"Stream ended before {expected!r}")

    async def test_lobby_board_identity_pm_and_quit(self):
        a, aw = await self.connect("v10-lab")
        b, bw = await self.connect("sync-lab")
        c, _ = await self.connect("mystic-lab")
        for reader in (a, b, c):
            await self.until(reader, b"ETERNAL LINK")
        aw.write(b"hello from native adapter protocol test\n")
        await aw.drain()
        for reader in (a, b, c):
            await self.until(reader, b"<LabCaller@v10-lab> hello from native adapter protocol test")
        bw.write(b"/pm v10-lab/42 private-test\n")
        await bw.drain()
        await self.until(a, b"[PM from LabCaller@sync-lab] private-test")
        await self.until(b, b"[PM to LabCaller@v10-lab] private-test")
        # Barrier ensures the third connection consumed all earlier broadcasts.
        cw = self.writers[2]
        cw.write(b"/who v10-lab\n")
        await cw.drain()
        seen = []
        while True:
            line = await asyncio.wait_for(c.readline(), 2)
            seen.append(line)
            if line.startswith(b"Lookup:"):
                break
        self.assertTrue(all(b"private-test" not in line for line in seen))
        self.assertTrue(any(b"v10-lab/42" in line for line in seen))
        aw.write(b"/quit\n")
        await aw.drain()
        self.assertEqual(await asyncio.wait_for(a.read(), 2), b"")

    async def test_reject_invalid_token_and_duplicate_identity(self):
        a, _ = await self.connect("v10-lab")
        await self.until(a, b"ETERNAL LINK")
        duplicate, _ = await self.connect("v10-lab")
        await self.until(duplicate, b"Already online or hub full.")
        bad, _ = await self.connect("sync-lab", token="wrong")
        await self.until(bad, b"Board authentication failed.")

    async def test_abrupt_disconnect_and_fresh_login(self):
        a, aw = await self.connect("v10-lab")
        await self.until(a, b"ETERNAL LINK")
        aw.transport.abort()
        for _ in range(50):
            if "v10-lab/42" not in self.hub.online:
                break
            await asyncio.sleep(.01)
        self.assertNotIn("v10-lab/42", self.hub.online)
        fresh, _ = await self.connect("v10-lab")
        await self.until(fresh, b"ETERNAL LINK")


if __name__ == "__main__":
    unittest.main(verbosity=2)
