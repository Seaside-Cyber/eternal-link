import sys,tempfile,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'hub'))
from hub import Hub,Caller
from test_social import Writer


class MultiroomTests(unittest.TestCase):
    def setUp(self):
        self.hub=Hub({'lab':'x'*64});self.addCleanup(self.hub.stats.close)
        self.a=Caller('lab/1','Ada@lab',Writer());self.b=Caller('lab/2','Bea@lab',Writer())
        for c in (self.a,self.b):self.hub.online[c.id]=c;self.hub.community.remember(c)

    def test_join_focus_part_and_inactive_message_labels(self):
        self.hub.command(self.a,'/join retro');self.hub.command(self.a,'/join ansi')
        self.assertEqual(self.a.rooms,{'lobby','retro','ansi'})
        self.a.writer.messages.clear();self.hub.command(self.b,'hello lobby')
        self.assertIn('[ROOM #lobby] <Bea@lab> hello lobby',self.a.writer.messages)
        self.hub.command(self.a,'/switch lobby');self.assertEqual(self.a.room,'lobby')
        self.hub.command(self.a,'/part retro');self.assertNotIn('retro',self.a.rooms)
        self.a.writer.messages.clear();self.hub.command(self.b,'/join retro');self.hub.command(self.b,'retro only')
        self.assertFalse(any('retro only' in line for line in self.a.writer.messages))
        self.hub.command(self.a,'/switch retro');self.assertEqual(self.a.room,'lobby')
        self.hub.command(self.a,'/part lobby');self.assertEqual(self.a.room,'ansi')
        self.hub.command(self.a,'/part ansi');self.assertEqual(self.a.rooms,{'lobby'})

    def test_staff_revocation_private_close_and_no_authority_leak(self):
        self.hub.admin('mod lab/1');self.hub.command(self.a,'/join staff');self.hub.command(self.a,'/switch lobby')
        self.hub.admin('relay-status down');self.assertTrue(any('[ROOM #staff]' in m for m in self.a.writer.messages))
        self.assertFalse(any('#staff' in m for m in self.b.writer.messages))
        self.hub.admin('unmod lab/1');self.a.writer.messages.clear();self.hub.admin('relay-status up')
        self.assertNotIn('staff',self.a.rooms);self.assertFalse(any('relay connected' in m for m in self.a.writer.messages))
        self.hub.command(self.a,'/private secret');self.hub.command(self.a,'/invite lab/2');self.hub.command(self.b,'/join secret')
        self.hub.command(self.b,'/switch lobby');self.hub.command(self.a,'private-text')
        self.assertIn('[ROOM #secret] <Ada@lab> private-text',self.b.writer.messages)
        self.hub.disconnect(self.a);self.assertNotIn('secret',self.b.rooms)
        self.assertEqual(self.b.room,'lobby')
        self.hub.command(self.b,'/switch secret');self.assertEqual(self.b.room,'lobby')

    def test_private_owner_has_no_public_operator_badge(self):
        self.hub.command(self.a,"/private secret")
        self.b.ui=True
        self.b.writer.messages.clear();self.hub.room_info()
        public=[json.loads(m[5:]) for m in self.b.writer.messages if m.startswith("UI | ")]
        member=next(m for m in public[-1]["members"] if m["id"]==self.a.id)
        self.assertEqual(member["role"], "")
        self.hub.command(self.b,"/who")
        self.assertFalse(any("@Ada" in m for m in self.b.writer.messages))

    def test_moderation_and_ghost_memberships(self):
        self.hub.admin('mod lab/1');self.hub.command(self.a,'/mode +m')
        self.hub.command(self.a,'/voice lab/2');self.hub.command(self.b,'/join retro');self.hub.command(self.b,'/switch lobby')
        self.hub.command(self.b,'voice preserved across focus changes')
        self.assertTrue(any('voice preserved' in m for m in self.a.writer.messages))
        self.hub.command(self.b,'/part lobby');self.assertNotIn('lab/2',self.hub.community.voice['lobby'])
        self.hub.command(self.a,'/private temporary');self.hub.command(self.a,'/join ansi');self.hub.command(self.a,'/join retro')
        self.hub.command(self.a,'/ghost')
        self.a.rooms={'lobby'}
        saved=self.hub.social.resume(self.a)
        self.assertEqual(saved[0],'retro');self.assertEqual(self.a.rooms,{'lobby','ansi','retro'})
        self.assertNotIn('temporary',self.a.rooms)


if __name__=='__main__':unittest.main()
