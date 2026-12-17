import asyncio
import unittest

from test_hub_protocol import ProtocolTests


class BoardControlsTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = ProtocolTests.asyncSetUp
    asyncTearDown = ProtocolTests.asyncTearDown
    connect = ProtocolTests.connect
    until = ProtocolTests.until

    async def test_sysop_delegation_stays_within_board(self):
        readers = {}
        for board, user in [("sync-lab", "owner"), ("sync-lab", "helper"), ("sync-lab", "peer"),
                            ("sync-lab", "backup"), ("mystic-lab", "outside")]:
            reader, writer = await self.connect(board, user=user, alias=user)
            await self.until(reader, b"ETERNAL LINK")
            readers[user] = reader, writer
        self.hub.admin("board-role sync-lab/owner sysop")
        self.hub.admin("board-role sync-lab/backup sysop")

        async def command(user, message, response):
            reader, writer = readers[user]
            writer.write(message.encode("ascii") + b"\n")
            await writer.drain()
            await self.until(reader, response)

        await command("helper", "/boardmod sync-lab/peer", b"verified sysop")
        await command("owner", "/boardmod mystic-lab/outside", b"verified sysop")
        await command("owner", "/boardmod sync-lab/helper", b"Board moderator granted")
        self.assertFalse(self.hub.community.operator(self.hub.online["sync-lab/helper"], {}))
        await command("helper", "/boardkick sync-lab/backup", b"within your assigned permissions")
        await command("helper", "/boardmute mystic-lab/outside", b"within your assigned permissions")
        await command("helper", "/boardmute sync-lab/peer", b"Muted by your board")
        await command("peer", "test message after mute", b"Your chat is muted")
        await command("peer", "/pm sync-lab/backup test", b"Your chat is muted")
        await command("helper", "/boardunmute sync-lab/peer", b"Board mute removed")
        await command("helper", "/boardkick sync-lab/peer", b"Disconnected from Eternal Link")
        await asyncio.wait_for(readers["peer"][0].read(), 2)
        self.hub.admin("board-role sync-lab/owner none")
        self.hub.admin("board-role sync-lab/owner sysop")
        self.assertFalse(self.hub.board_moderation.moderator("sync-lab/helper"))

    async def test_majormud_is_public_with_relevant_entry_notice(self):
        reader, writer = await self.connect("sync-lab")
        await self.until(reader, b"ETERNAL LINK")
        writer.write(b"/join majormud\n")
        await writer.drain()
        await self.until(reader, b"Room: #majormud")
        await self.until(reader, b"Post your board, class, level")
