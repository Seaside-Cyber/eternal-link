import asyncio
from pathlib import Path
import tempfile
import time
import unittest

from network_control import NETWORK, read_network
from test_hub_protocol import ProtocolTests, module


class NetworkControlTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = ProtocolTests.asyncSetUp
    asyncTearDown = ProtocolTests.asyncTearDown
    connect = ProtocolTests.connect
    until = ProtocolTests.until

    async def test_pause_one_board_then_reopen_without_key_change(self):
        paused, _ = await self.connect("sync-lab")
        other, other_writer = await self.connect("mystic-lab")
        await self.until(paused, b"ETERNAL LINK")
        await self.until(other, b"ETERNAL LINK")
        self.assertIn("Disconnected 1", self.hub.admin("pause-link sync-lab 5"))
        await self.until(paused, b"Your board is temporarily paused")
        await asyncio.wait_for(paused.read(), 2)
        retry, _ = await self.connect("sync-lab")
        await self.until(retry, b"Board paused. Please try again later.")
        other_writer.write(b"Other board is still online\n")
        await other_writer.drain()
        await self.until(other, b"Other board is still online")
        self.assertTrue(self.hub.authenticate_board("sync-lab", self.tokens["sync-lab"]))

        # Advance this specific hold beyond its deadline and exercise automatic expiry.
        with self.hub.stats:
            self.hub.stats.execute("UPDATE link_hold SET until=? WHERE target='sync-lab'", (int(time.time()) - 1,))
        self.hub.network_control.expire()
        resumed, _ = await self.connect("sync-lab")
        await self.until(resumed, b"ETERNAL LINK")
        events = self.hub.stats.execute("SELECT event,detail FROM connection_event WHERE board='sync-lab'").fetchall()
        self.assertIn(("disconnected", "Board paused"), events)
        self.assertIn(("rejected", "Board paused"), events)
        self.assertIn(("resumed", "Timed pause expired"), events)

    async def test_network_pause_covers_all_admission_and_preserves_board_holds(self):
        first, _ = await self.connect("sync-lab")
        second, _ = await self.connect("mystic-lab")
        await self.until(first, b"ETERNAL LINK")
        await self.until(second, b"ETERNAL LINK")
        self.hub.web_guest_secret = "g" * 64
        self.assertIn("Disconnected 2", self.hub.admin("pause-link @network manual"))
        for reader in (first, second):
            await self.until(reader, b"Eternal Link is temporarily paused")
            await asyncio.wait_for(reader.read(), 2)
        denied, _ = await self.connect("mystic-lab")
        await self.until(denied, b"Network paused.")
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.writers.append(writer)
        writer.write(b'{"web_guest":"' + self.hub.web_guest_secret.encode() + b'"}\n')
        await writer.drain()
        await self.until(reader, b"Network paused.")

        self.hub.admin("pause-link sync-lab manual")
        self.hub.admin("resume-link @network")
        still_paused, _ = await self.connect("sync-lab")
        await self.until(still_paused, b"Board paused.")
        restored, _ = await self.connect("mystic-lab")
        await self.until(restored, b"ETERNAL LINK")


class RestartTests(unittest.TestCase):
    def test_indefinite_hold_and_log_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.sqlite3"
            first = module.Hub({"bbs": "b"*64}, path)
            first.network_control.connected("bbs", "BBS or relay client")
            first.admin("pause-link @network manual")
            first.stats.close()
            new = module.Hub({"bbs": "b"*64}, path)
            try:
                holds, _, events, _ = read_network(path)
                self.assertIn(NETWORK, holds)
                self.assertIsNone(holds[NETWORK])
                self.assertEqual(new.network_control.blocked("bbs"), NETWORK)
                self.assertTrue(any(row[2:] == ("disconnected", "Hub restarted before a clean disconnect") for row in events))
                self.assertTrue(all("b"*64 not in str(row) for row in events))
            finally:
                new.stats.close()
