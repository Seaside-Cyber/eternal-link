"""Dialtone service, privacy, master controls and real room protocol."""
import asyncio
from datetime import date
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / 'hub'))
from hub import Hub
from host_bot import BOT_BOARD, BOT_ID, BOT_NAME
from host_feed import rss_items, public_https


class HostTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = Hub({'one':'a'*64,'two':'b'*64})
        self.now = 1000
        self.hub.bot.clock = lambda:self.now
        self.hub.bot.today = lambda:date(2026,12,18)
        self.server = await asyncio.start_server(self.hub.connect,'127.0.0.1',0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.writers=[]
        self.hub.admin('bot on')

    async def asyncTearDown(self):
        for writer in self.writers: writer.close()
        for writer in self.writers: await writer.wait_closed()
        for _ in range(100):
            if not self.hub.online:break
            await asyncio.sleep(.01)
        self.server.close();await self.server.wait_closed()
        await self.hub.bot.close();self.hub.stats.close()

    async def connect(self, board, user='42', name='Caller'):
        reader,writer=await asyncio.open_connection('127.0.0.1',self.port)
        self.writers.append(writer)
        writer.write(json.dumps(dict(board=board,token=('a' if board=='one' else 'b')*64,user=user,alias=name,terminal_ui=True)).encode()+b'\n')
        await writer.drain()
        roster=await self.until(reader,b'"type": "room"')
        members=json.loads(roster.decode()[5:])['members']
        self.assertTrue(any(member.get('service') and member['id']==BOT_ID and member['role']=='@' for member in members))
        await self.until(reader,b'Dialtone [BOT]')
        return reader,writer

    async def until(self, reader, expected):
        async with asyncio.timeout(3):
            while line:=await reader.readline():
                if expected in line:return line
        self.fail(f'Missing {expected!r}')

    async def send(self, writer, line):
        writer.write(line.encode()+b'\n');await writer.drain()
        await asyncio.sleep(.03)

    async def test_host_chat_and_private_data(self):
        r,w=await self.connect('one',name='Signal Keeper')
        await self.until(r,b'<Dialtone@eternal-link-bot>')
        r2,w2=await self.connect('two',name='Signal Keeper')
        self.assertEqual(self.hub.admin('bot-master add one/42'),'Bot master updated.')
        self.assertTrue(self.hub.room_operator(self.hub.online['one/42'],'lobby'))
        self.assertFalse(self.hub.room_operator(self.hub.online['two/42'],'lobby'))
        await self.send(w2,'/bot off');await self.until(r2,b'Only a designated')
        await self.send(w,'!joke');await self.until(r2,b'<Dialtone@eternal-link-bot>')
        self.now += 6
        await self.send(w,'@Dialtone I use MegaMUD');await self.until(r2,b'<Dialtone@eternal-link-bot>')
        self.assertEqual(self.hub.stats.execute("SELECT score FROM bot_interest WHERE topic='majormud'").fetchone(),(1,))
        self.assertFalse(self.hub.board_registered('random-test-board'))
        self.assertTrue(self.hub.board_registered(BOT_BOARD))
        self.assertNotIn(BOT_ID,self.hub.online)
        await self.send(w,'/bot region Europe');await self.until(r,b'Coarse region saved')
        await self.send(w,'/bot region clear');await self.until(r,b'Region cleared')
        await self.send(w,'/bot greet off');await self.until(r,b'greet: off')
        await self.send(w,'/bot add news 2026-12-18 | Scene headline | https://example.org/news');await self.until(r,b'Saved #')
        self.assertIn('Scene headline',self.hub.bot.news())
        self.now+=6
        self.hub.online['one/42'].recent.clear()
        await self.send(w,'/create invite hidden-room');await self.until(r,b'CHANNELS | focus #hidden-room')
        before=self.hub.stats.execute('SELECT sum(score) FROM bot_interest').fetchone()
        await self.send(w,'@Dialtone ANSI my private text')
        self.assertEqual(self.hub.stats.execute('SELECT sum(score) FROM bot_interest').fetchone(),before)
        self.assertIn('Christmas',self.hub.bot.holiday())

    async def test_arts_and_idle_quiet(self):
        r,w=await self.connect('one')
        await self.send(w,'/join ansi');await self.until(r,b'Dialtone [BOT]')
        self.now+=6;await self.send(w,'!art matrix');await self.until(r,b'ANSI gallery: Matrix');await self.until(r,b':block:')
        self.hub.bot.last_activity['ansi']=self.now
        self.hub.bot.next_feed=10**9
        self.now+=601;self.hub.bot.tick();await self.until(r,b'<Dialtone@eternal-link-bot>')
        self.assertEqual(self.hub.bot.last_post['ansi'],self.now)
        self.hub.community.quiet.add('ansi');self.now+=601;self.hub.bot.tick()
        self.assertNotEqual(self.hub.bot.last_post['ansi'],self.now)

    def test_dj_voice_migrates_only_stock_greetings(self):
        from host_bot import Dialtone
        from host_content import GREETING_UPDATES, JOKE_INTROS, JOKES, TOPIC_INTROS
        db = self.hub.stats
        (old, new), (deleted_old, deleted_new) = GREETING_UPDATES[:2]
        row = db.execute("SELECT id FROM bot_content WHERE text=?", (new,)).fetchone()[0]
        with db:
            db.execute("DELETE FROM bot_settings WHERE key='dj_voice'")
            db.execute("UPDATE bot_content SET text=? WHERE id=?", (old, row))
            db.execute("DELETE FROM bot_content WHERE text=?", (deleted_new,))
            db.execute("INSERT INTO bot_content(kind,text) VALUES ('greeting','My custom greeting, {name}!')")
            db.execute("UPDATE bot_settings SET value='15' WHERE key='interval'")
        updated = Dialtone(self.hub)
        self.assertEqual(db.execute("SELECT text FROM bot_content WHERE id=?", (row,)).fetchone()[0], new)
        self.assertIsNone(db.execute("SELECT id FROM bot_content WHERE text IN (?,?)", (deleted_old, deleted_new)).fetchone())
        self.assertIsNotNone(db.execute("SELECT id FROM bot_content WHERE text='My custom greeting, {name}!'").fetchone())
        self.assertEqual(updated.setting('interval'), '15')
        self.assertEqual(updated.setting('enabled'), '1')
        joke = updated.feature('joke','lobby')
        self.assertTrue(joke.startswith(JOKE_INTROS))
        self.assertTrue(any(joke.endswith(item) for item in JOKES))
        self.assertTrue(updated.topic('retro').startswith(TOPIC_INTROS))
        long_link = 'https://example.org/'+'x'*250
        self.assertEqual(updated.segue('site',long_link,('One for your bookmarks:',)), long_link)
        with db:
            db.execute("UPDATE bot_content SET text=? WHERE id=?", (old,row))
        Dialtone(self.hub)
        self.assertEqual(db.execute("SELECT text FROM bot_content WHERE id=?", (row,)).fetchone()[0],old)

    def test_gallery_rendered_in_existing_terminal_client(self):
        sys.path.insert(0, str(Path(__file__).parents[1] / 'doors/stdio'))
        from screen import Screen, CSI
        from door import display
        from host_content import ARCHIVE_ART
        for key, (_, _, _, rows) in ARCHIVE_ART.items():
            with self.subTest(work=key):
                screen = Screen(lambda _: None, lambda line: display(line, True, 'cp437'))
                screen.feed(b'CHANNELS | focus #ansi | #ansi')
                for row in rows:
                    screen.feed(('<'+BOT_NAME+'> '+row).encode('ascii'))
                output = screen.transcript(53)
                plain = CSI.sub(b'', b''.join(output))
                self.assertNotIn(b':block:', plain)
                self.assertTrue(b'\xdb' in plain or b'\xb1' in plain)
                self.assertTrue(all(len(CSI.sub(b'', line))<=53 for line in output))

    def test_feed_validation_and_date_parsing(self):
        for value in ['http://example.org/rss','https://user:password@example.org/rss','https://example.org:8443/rss','https://example.org/rss#secret']:
            with self.assertRaises(ValueError):public_https(value)
        data=b'<rss><channel><item><title>Scene News</title><link>https://example.org/a</link><pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Undated</title><link>https://example.org/b</link></item></channel></rss>'
        self.assertEqual(list(rss_items(data)),[('2026-12-18','Scene News','https://example.org/a')])
        with self.assertRaises(ValueError):list(rss_items(b'<!DOCTYPE rss><rss/>'))
