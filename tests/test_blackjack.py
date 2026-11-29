import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))
from blackjack import Blackjack, total
from hub import Hub, Caller
from test_social import Writer


class BlackjackTests(unittest.TestCase):
    def test_soft_aces_natural_and_atomic_persistent_balance(self):
        self.assertEqual(total([1, 1, 9]), 21)
        with tempfile.TemporaryDirectory() as temp:
            db = str(Path(temp)/'hub.sqlite3')
            hub = Hub({'lab':'test'}, db)
            who = Caller('lab/1','Ada@lab',Writer())
            hub.online[who.id] = who
            deck = iter([1,13,10,8,10,7,10,6,10])
            hub.blackjack.draw = lambda: next(deck)
            hub.command(who, '/blackjack join 10')
            self.assertEqual(hub.blackjack.points(who),1015)
            hub.command(who, '/blackjack join 20')
            hub.command(who, 'chat during hand')
            self.assertTrue(any('chat during hand' in s for s in who.writer.messages))
            self.assertEqual(hub.blackjack.points(who),995)
            hub.stats.close()
            second = Hub({'lab':'test'}, db)
            second.blackjack.draw = lambda: next(deck)
            second.online[who.id] = who
            second.command(who, '/blackjack stand')
            self.assertEqual(second.blackjack.points(who),1035)
            self.assertFalse(second.stats.execute('SELECT * FROM blackjack').fetchall())
            second.stats.close()

    def test_two_callers_moderation_private_room_and_no_double_settlement(self):
        hub=Hub({'lab':'test'})
        self.addCleanup(hub.stats.close)
        a=Caller('lab/1','A@lab',Writer());b=Caller('lab/2','B@lab',Writer())
        hub.online={a.id:a,b.id:b}
        hub.blackjack.draw=lambda: 8
        for c in (a,b):hub.command(c,'/blackjack join 10')
        self.assertEqual(hub.stats.execute('SELECT count(*) FROM blackjack').fetchone()[0],2)
        hub.command(a,'/blackjack leave');balance=hub.blackjack.points(a)
        self.assertTrue(any('Hand complete:' in m for m in a.writer.messages))
        self.assertFalse(any('Hand complete:' in m for m in b.writer.messages))
        hub.command(a,'/blackjack leave');self.assertEqual(hub.blackjack.points(a),balance)
        hub.command(a,'/private secret');hub.command(a,'/blackjack join 10')
        self.assertIn('public rooms',a.writer.messages[-1])
        hub.command(a,'/join lobby');hub.admin('mod lab/1');hub.command(a,'/mode +m')
        hub.command(b,'/blackjack hit');self.assertIn('moderated',b.writer.messages[-1])

    def test_join_snapshot_only_reaches_the_joiner_and_matches_the_room(self):
        hub=Hub({'lab':'test'});self.addCleanup(hub.stats.close)
        a=Caller('lab/1','A@lab',Writer());b=Caller('lab/2','B@lab',Writer());c=Caller('lab/3','C@lab',Writer())
        hub.online={who.id:who for who in (a,b,c)};hub.blackjack.draw=lambda:8
        hub.command(a,'/join retro');hub.command(a,'/blackjack join 10')
        for who in (a,b,c):who.writer.messages.clear()
        hub.command(b,'/join retro')
        self.assertTrue(any(m.startswith('TABLE | BLACKJACK / retro') and 'lab/1: 8 8' in m for m in b.writer.messages))
        self.assertFalse(any(m.startswith('TABLE |') for m in a.writer.messages+c.writer.messages))
        c.writer.messages.clear();hub.blackjack.snapshot(c)
        self.assertFalse(any(m.startswith('TABLE |') for m in c.writer.messages))
        a.writer.messages.clear();hub.blackjack.snapshot(a)
        self.assertTrue(any('Your cards: 8 8 (16); dealer shows 8.' in m for m in a.writer.messages))
        self.assertFalse(any('Your cards' in m for m in b.writer.messages+c.writer.messages))


if __name__=='__main__':unittest.main()
