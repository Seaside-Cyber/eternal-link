from pathlib import Path
import tempfile
import unittest

from irc_relay import allowed, from_irc, to_irc
from relay_config import Route, read, save, validate


class RelayRoutesTests(unittest.TestCase):
    def test_runtime_mappings_and_disable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "relay.json"
            config = dict(managed_file=path)
            first = Route.parse("#irc", "irc.example.net", 6697, "#community", "ExampleRelay")
            second = Route.parse("#majormud", "mud.example.net", 6697, "#mud", "MudRelay")
            save(path, True, [first, second])
            self.assertEqual(read(path), (True, [first, second]))
            self.assertTrue(allowed(config, first))
            self.assertTrue(allowed(config, second))
            self.assertEqual(from_irc(":Caller!u@server PRIVMSG #mud :Meet at the inn", "MudRelay", second.channel),
                             "[IRC Caller] Meet at the inn")
            self.assertIsNone(from_irc(":Caller!u@server PRIVMSG #community :not here", "MudRelay", second.channel))
            self.assertIsNone(to_irc("[PM from A@bbs] never forward this", "irc-bridge", second.channel))
            self.assertIsNone(to_irc("[ROOM #lobby] <A@bbs> other room", "irc-bridge", second.channel))
            self.assertIsNone(to_irc("<EternalIRC@irc-bridge> relayed once", "irc-bridge", second.channel))
            self.assertEqual(to_irc("<Bram@bbs> LFG", "irc-bridge", second.channel),
                             "PRIVMSG #mud :[EL Bram@bbs] LFG")
            save(path, False, [first, second])
            self.assertFalse(allowed(config, first))
            self.assertFalse(allowed(config, second))

    def test_rejects_private_rooms_and_ambiguous_routes(self):
        for fields in [
            ("staff", "irc.example.net", 6697, "#public", "Relay"),
            ("irc", "127.0.0.1", 6697, "#public", "Relay"),
            ("irc", "irc.example.net", 6697, "#bad\r\nQUIT", "Relay"),
        ]:
            with self.assertRaises(ValueError):
                Route.parse(*fields)

        first = Route.parse("irc", "irc.example.net", 6697, "#public", "Relay")
        duplicate = Route.parse("majormud", "irc.example.net", 6697, "#PUBLIC", "Other")
        with self.assertRaises(ValueError):
            validate(True, [first, duplicate])


class RelayWireTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_routes_connect_and_forward_to_their_own_rooms(self):
        import asyncio
        from unittest.mock import patch
        from hub import Hub
        from irc_relay import connect
        from test_hub_protocol import ProtocolTests

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        route_file = Path(temp.name) / "mappings.json"
        routes = [
            Route.parse("irc", "irc.example.net", 6697, "#coffee", "CoffeeRelay"),
            Route.parse("majormud", "irc.example.net", 6697, "#mud", "MUDRelay"),
        ]
        save(route_file, True, routes)
        hub = Hub({"eternal-irc": "c" * 64, "preview": "b" * 64})
        hub.relay_routes_file = route_file
        hub.refresh_irc_routes()
        hub_server = await asyncio.start_server(hub.connect, "127.0.0.1", 0)
        self.hub = hub
        self.writers = []
        self.tokens = {"preview": "b" * 64}
        self.port = hub_server.sockets[0].getsockname()[1]
        queues = {route.channel: asyncio.Queue() for route in routes}
        connections = {}

        async def irc_peer(reader, writer):
            try:
                nick = (await reader.readline()).decode().split()[1]
                await reader.readline()
                writer.write(f":irc 001 {nick} :Welcome\r\n".encode())
                channel = (await reader.readline()).decode().split()[1]
                connections[channel] = writer
                writer.write(f":irc 366 {nick} {channel} :End of names\r\n".encode())
                await writer.drain()
                while data := await reader.readline():
                    await queues[channel].put(data.decode().strip())
            finally:
                writer.close()

        fake_server = await asyncio.start_server(irc_peer, "127.0.0.1", 0)

        async def open_fake(_config, _route):
            return await asyncio.open_connection("127.0.0.1", fake_server.sockets[0].getsockname()[1])

        try:
            config = dict(hub_port=self.port, board="eternal-irc", token="c" * 64, managed_file=route_file)
            with patch("irc_relay.irc_connection", open_fake):
                workers = [asyncio.create_task(connect(config, route)) for route in routes]
                try:
                    async with asyncio.timeout(3):
                        while any("eternal-irc/" + route.account not in hub.online for route in routes):
                            await asyncio.sleep(.02)
                    mud, mud_writer = await ProtocolTests.connect(self, "preview", user="mud")
                    cafe, cafe_writer = await ProtocolTests.connect(self, "preview", user="cafe")
                    for reader, writer, room in [(mud, mud_writer, "majormud"), (cafe, cafe_writer, "irc")]:
                        await ProtocolTests.until(self, reader, b"ETERNAL LINK")
                        writer.write(f"/join {room}\n".encode())
                        await writer.drain()
                        await ProtocolTests.until(self, reader, f"Room: #{room}".encode())
                    mud_writer.write(b"roll call from MajorMUD\n")
                    await mud_writer.drain()
                    result = await asyncio.wait_for(queues["#mud"].get(), 2)
                    self.assertTrue(result.startswith("PRIVMSG #mud :"))
                    self.assertIn("roll call from MajorMUD", result)
                    self.assertTrue(queues["#coffee"].empty())

                    connections["#coffee"].write(b":Guest!u@h PRIVMSG #coffee :Hello from IRC\r\n")
                    await connections["#coffee"].drain()
                    await ProtocolTests.until(self, cafe, b"[IRC Guest] Hello from IRC")
                    save(route_file, False, routes)
                    hub.refresh_irc_routes()
                    mud_writer.write(b"relay disabled message\n")
                    await mud_writer.drain()
                    await ProtocolTests.until(self, mud, b"relay disabled message")
                    with self.assertRaises(TimeoutError):
                        await asyncio.wait_for(queues["#mud"].get(), .15)
                finally:
                    for task in workers:
                        task.cancel()
                    await asyncio.gather(*workers, return_exceptions=True)
        finally:
            for writer in self.writers:
                writer.close()
                await writer.wait_closed()
            for writer in connections.values():
                writer.close()
            async with asyncio.timeout(3):
                while hub.online:
                    await asyncio.sleep(.02)
            for server in (fake_server, hub_server):
                server.close()
                await server.wait_closed()
            hub.stats.close()
