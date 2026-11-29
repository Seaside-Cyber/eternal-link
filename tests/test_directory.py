"""Directory acceptance: identity, authorization, timing, privacy and migration."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]/'hub'))
from hub import Hub, Caller, PUBLIC
from test_social import Writer


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=str(Path(self.temp.name)/'hub.sqlite3')
        self.hub=Hub({'a':'a'*64,'b':'b'*64},self.path)
        self.addCleanup(lambda:self.hub.stats.close())
        self.a=self.add('a/1','Ada');self.b=self.add('b/1','Bea')

    def add(self,account,handle):
        c=Caller(account,handle+'@'+account.split('/')[0],Writer())
        self.hub.community.remember(c);self.hub.online[account]=c
        return c

    def output(self,caller,command):
        caller.writer.messages.clear();self.hub.command(caller,command)
        return '\n'.join(caller.writer.messages)

    def test_persistence_offline_exact_ids_and_case_insensitive_handles(self):
        self.output(self.b,'/profile bio Public biography')
        self.output(self.b,'/status {cyan}Reading{reset}')
        self.hub.disconnect(self.b)
        self.assertIn('Offline',self.output(self.a,'/profile b/1'))
        self.assertIn('Public biography',self.output(self.a,'/profile bEa'))
        self.hub.stats.close();self.hub=Hub({'a':'a'*64,'b':'b'*64},self.path)
        self.assertIn('Public biography',self.output(self.a,'/profile Bea@b'))
        self.assertIn('Reading',self.output(self.a,'/profile b/1'))
        b=self.add('b/1','Renamed')
        self.assertEqual(b.status,'{cyan}Reading{reset}')
        self.assertIn('Renamed@b',self.output(self.a,'/profile b/1'))
        self.assertIn('unavailable',self.output(self.a,'/profile Bea'))
        self.output(b,'/status -');self.output(b,'/profile bio -')
        self.assertNotIn('Public biography',self.output(self.a,'/profile b/1'))
        self.assertEqual(self.hub.stats.execute('SELECT status FROM caller_profile WHERE id=?',('b/1',)).fetchone()[0],'')

    def test_ambiguous_handles_and_literal_search_pagination(self):
        self.add('a/2','Bea')
        result=self.output(self.a,'/profile bea')
        self.assertIn('Ambiguous',result);self.assertIn('a/2',result);self.assertIn('b/1',result)
        self.assertNotIn('Public bio',result)
        self.assertIn('b/1',self.output(self.a,'/profile Bea@b'))
        for n in range(3,12):self.add(f'a/{n}','Member'+str(n))
        page=self.output(self.a,'/users')
        self.assertIn('page 1/6',page);self.assertIn('Next:',page)
        self.assertLessEqual(len(page.splitlines()),12)
        self.assertIn('page 2/6',self.output(self.a,'/users --page 2'))
        self.assertIn('2 users',self.output(self.a,'/find bEa'))
        self.assertIn('0 users',self.output(self.a,"/users %' OR 1=1 --"))
        self.assertIn('Page unavailable',self.output(self.a,'/users --page 999999'))
        self.assertIn('Use /users',self.output(self.a,'/users --page 0'))

    def test_afk_clock_status_and_idle_are_separate(self):
        with patch('hub.time.monotonic',return_value=1000):self.output(self.b,'/afk Tea break')
        with patch('hub.time.monotonic',return_value=1065):self.output(self.b,'/status Reading')
        with patch('community.time.monotonic',return_value=1125):
            output=self.output(self.a,'/who Bea')
        self.assertIn('idle 01m 00s',output);self.assertIn('AFK 02m 05s',output)
        self.assertIn('Tea break',output);self.assertIn('Public status (user): Reading',output)
        with patch('hub.time.monotonic',return_value=1130):self.output(self.b,'/afk Coffee')
        self.assertIsNone(self.b.away_since)
        self.output(self.b,'/back');self.assertIsNone(self.b.away_since)
        self.assertNotIn('AFK',self.output(self.a,'/who Bea'))

    def test_roles_trusted_scope_revocation_and_art_cannot_grant(self):
        self.add('a/9','Sysop')
        self.assertEqual(self.hub.community.badges('a/9'),'None')
        self.output(self.b,'/badge SYSOP|STAFF|ADMIN')
        self.output(self.b,'/mod b/1');self.output(self.b,'/board-role b/1 sysop')
        self.assertEqual(self.hub.community.badges('b/1'),'None')
        self.hub.admin('board-role b/1 sysop')
        result=self.output(self.a,'/profile b/1')
        self.assertIn('Board Sysop (b)',result);self.assertNotIn('Network Staff',result)
        self.assertFalse(self.hub.community.operator(self.b,{}))
        self.assertIn('unavailable',self.output(self.b,'/join staff'))
        self.hub.admin('mod b/1');self.output(self.b,'/join staff')
        self.assertIn('Network Staff (moderator)',self.output(self.a,'/profile b/1'))
        self.hub.admin('unmod b/1');self.assertEqual(self.b.room,'lobby')
        self.hub.admin('board-role b/1 none')
        self.assertEqual(self.hub.community.badges('b/1'),'None')
        self.assertNotIn('Network Staff',self.output(self.a,'/profile b/1'))
        self.hub.admin('board-role b/1 staff');self.hub.admin('mod b/1')
        self.hub.stats.close();self.hub=Hub({'a':'a'*64,'b':'b'*64},self.path)
        self.assertIn('Board Staff (b)',self.hub.community.badges('b/1'))
        self.assertTrue(self.hub.community.operator(self.b,{}))

    def test_room_names_and_private_content_have_one_visibility_policy(self):
        self.output(self.b,'/private secret-place')
        self.output(self.b,'private sentinel')
        for cmd in ('/who','/users','/profile b/1','/look Bea'):
            result=self.output(self.a,cmd)
            self.assertNotIn('secret-place',result);self.assertNotIn('private sentinel',result)
            self.assertNotIn('room operator',result)
        self.assertIn('#secret-place',self.output(self.b,'/profile b/1'))
        self.output(self.b,'/pm a/1 pm-sentinel')
        self.hub.admin('mod b/1');self.output(self.b,'/join staff')
        self.hub.admin('relay-status down')
        for cmd in ('/who Bea','/users Bea','/profile b/1','/look Bea'):
            result=self.output(self.a,cmd)
            for forbidden in ('#staff','pm-sentinel','IRC relay disconnected','a'*64,'b'*64):
                self.assertNotIn(forbidden,result)
            self.assertIn('(hidden)',result)
        self.hub.admin('mod a/1')
        self.assertIn('#staff',self.output(self.a,'/who Bea'))
        self.hub.admin('unmod a/1')
        self.assertNotIn('#staff',self.output(self.a,'/who Bea'))

    def test_existing_database_migrates_and_profile_is_bounded(self):
        old=sqlite3.connect(':memory:')
        old.execute("CREATE TABLE caller_profile(id TEXT PRIMARY KEY,handle TEXT,bio TEXT,link TEXT,website TEXT,location TEXT)")
        from community import Community
        community=Community(old)
        self.assertIn('status',[row[1] for row in old.execute('PRAGMA table_info(caller_profile)')]);old.close()
        for field in ('bio','location','link','website'):
            value=('https://example.invalid/'+('a'*100)) if field in {'link','website'} else 'word '*30
            self.output(self.b,f'/profile {field} {value}')
        self.output(self.b,'/status '+'S'*64)
        self.output(self.b,'/afk '+'A'*32)
        output=self.output(self.a,'/profile Bea')
        self.assertLessEqual(len(output.splitlines()),10)
        self.assertIn('Next:',output)
        output2=self.output(self.a,'/profile Bea --page 2')
        self.assertIn('Public social',output2)


if __name__=='__main__':unittest.main()
