"""Security boundaries and persisted caller flows, before real-board acceptance."""
import sys,unittest,tempfile,json,time,os
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parents[1]/'hub'),str(Path(__file__).parents[1]/'doors/stdio')]
from hub import Hub,Caller
from test_social import Writer
from screen import Screen
from message_style import style
from audit_archive import PublicArchive

class CallerFlow(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.path=str(Path(self.tmp.name)/'hub.sqlite');self.h=Hub({'a':'x'*64,'b':'y'*64},self.path)
  self.addCleanup(lambda:self.h.stats.close());self.a=self.add('a/1','Alex@a');self.b=self.add('b/2','Amy@b');self.c=self.add('a/3','Amy@a')
 def add(self,key,name):
  c=Caller(key,name,Writer());c.writer.close=lambda:None;c.ui=True;c.menus=True;self.h.online[key]=c;self.h.community.remember(c);return c
 def do(self,c,text):c.writer.messages.clear();self.h.command(c,text);return '\n'.join(c.writer.messages)
 def test_persistent_room_acl_and_authority_after_restart(self):
  self.do(self.a,'/create invite quiet | Hidden topic | Hidden memo');self.do(self.a,'/invite Amy@b');self.do(self.b,'/join quiet')
  self.assertIn('Only a room operator',self.do(self.b,'/mode +m'))
  self.do(self.a,'/mode +m');self.assertIn('moderated',self.do(self.b,'blocked'))
  self.do(self.a,'/mode +v Amy@b');self.do(self.b,'voiced-proof');self.assertIn('voiced-proof','\n'.join(self.a.writer.messages))
  self.do(self.a,'/mode +o Amy@b');self.do(self.b,'/topic Changed secret')
  self.assertIn('Changed secret',self.do(self.a,'/topic'))
  self.do(self.a,'/owner Amy@b');self.assertIn('b/2',self.do(self.b,'/room'))
  self.assertFalse(self.h.community.operator(self.b,{}))
  self.do(self.b,'/ban Alex@a');self.assertNotIn('quiet',self.a.rooms);self.assertIn('unavailable',self.do(self.a,'/join quiet'))
  self.h.stats.close();self.h=Hub({'a':'x'*64,'b':'y'*64},self.path)
  b=self.add('b/2','Amy@b');a=self.add('a/1','Alex@a');c=self.add('a/3','Amy@a')
  self.assertTrue(self.h.room_operator(b,'quiet'));self.assertIn('quiet',self.h.community.quiet)
  self.assertFalse(self.h.room_access(a,'quiet'));self.assertNotIn('quiet',self.do(c,'/rooms'))
  self.do(b,'/join quiet');self.assertIn('Changed secret',self.do(b,'/topic'))
  self.do(b,'/unban a/1');self.do(b,'/invite Alex@a');self.do(a,'/join quiet');self.assertEqual(a.room,'quiet')
  self.assertFalse(self.h.room_operator(a,'quiet')) # ban revoked prior scoped operator grant
 def test_private_room_creation_invitation_and_nonmember_isolation(self):
  self.assertIn('Persistent room created',self.do(self.a,'/create private after-hours | Private topic | -'))
  self.assertNotIn('after-hours',self.do(self.c,'/rooms'))
  self.assertIn('unavailable',self.do(self.c,'/join #after-hours'))
  self.assertIn('Invited Amy@b',self.do(self.a,'/invite Amy@b'))
  self.assertIn('invited you to a private room','\n'.join(self.b.writer.messages))
  self.assertIn('[invite-only]',self.do(self.b,'/rooms 2'))
  self.do(self.b,'/join #after-hours')
  self.assertEqual(self.b.room,'after-hours')
  self.do(self.c,'/rooms');self.do(self.a,'private-room-sentinel')
  self.assertIn('private-room-sentinel','\n'.join(self.b.writer.messages))
  self.assertNotIn('private-room-sentinel','\n'.join(self.c.writer.messages))
  self.assertIn('Only a room operator',self.do(self.b,'/invite Amy@a'))

 def test_actions_ambiguity_voice_mute_ignore_and_history(self):
  self.assertIn('Ambiguous',self.do(self.a,'/hug Amy'))
  self.assertFalse(any('hugs Amy' in m for m in self.b.writer.messages))
  for command,verb in (('/hug','hugs'),('/highfive','high-fives'),('/wave','waves to'),('/cheer','cheers for'),('/coffee','hands'),('/salute','salutes'),('/toast','raises a glass to')):
   self.do(self.a,command+' Amy@b');self.assertTrue(any('* Alex@a '+verb+' Amy@b' in m for m in self.c.writer.messages))
  self.assertIn('* Alex@a is waving to you.',self.b.writer.messages)
  self.assertIn('* Alex@a waves to Amy@b.',self.c.writer.messages)
  self.assertIn('hugs Amy@b',self.do(self.c,'/catchup'))
  self.do(self.b,'/ignore Alex@a');self.b.writer.messages.clear();self.do(self.a,'/hug Amy@b');self.assertFalse(any('hugs' in m for m in self.b.writer.messages));self.assertNotIn('hugs Amy@b',self.do(self.b,'/catchup'))
  self.assertIn('unavailable',self.do(self.a,'/pm b/2 private-not-delivered'))
  self.h.admin('mod a/3');self.do(self.c,'/mode +m');self.assertIn('moderated',self.do(self.a,'/hug Amy@b'))
  self.do(self.c,'/voice a/1');self.h.muted.add(self.a.id);self.assertIn('muted',self.do(self.a,'/wave Amy@b'))
  self.h.muted.clear();self.do(self.b,'/join retro');self.do(self.b,'/part lobby');self.assertIn('left',self.do(self.a,'/coffee Amy@b'))
 def test_pm_lookup_and_no_leaks(self):
  self.assertIn('Ambiguous',self.do(self.a,'/pmopen Amy'));self.assertIn('pm_open',self.do(self.a,'/pmopen Amy@b'))
  self.c.writer.messages.clear();self.do(self.a,'/pm Amy@b private-unique');self.assertIn('private-unique','\n'.join(self.b.writer.messages));self.assertNotIn('private-unique','\n'.join(self.c.writer.messages));self.assertNotIn('private-unique',self.do(self.c,'/catchup'))
  self.do(self.a,'/private secret');self.do(self.a,'secret-text');self.assertIn('hidden',self.h.community.channel(self.c,self.a,self.h.private,self.h.public));self.assertNotIn('secret',self.do(self.c,'/rooms'))
 def test_key_management_restart_and_role_gated_status(self):
  key=self.h.admin('board-add new').rsplit(' ',1)[-1];self.assertTrue(self.h.authenticate_board('new',key));self.assertFalse(self.h.authenticate_board('a','wrong'))
  replacement=self.h.admin('board-rotate a').rsplit(' ',1)[-1];self.assertFalse(self.h.authenticate_board('a','x'*64));self.assertTrue(self.h.authenticate_board('a',replacement))
  self.h.admin('board-revoke b');self.assertFalse(self.h.authenticate_board('b','y'*64))
  self.assertIn('required',self.do(self.c,'/linkstatus'));self.h.admin('board-role a/3 sysop');self.assertIn('SYSOP DASHBOARD',self.do(self.c,'/linkstatus'))
  self.h.count(self.c,'session');self.h.count(self.c,'message');self.assertIn('Unique callers: 1',self.do(self.c,'/linkstatus'))
  self.h.stats.close();self.h=Hub({'a':'x'*64,'b':'y'*64},self.path);self.assertTrue(self.h.authenticate_board('a',replacement));self.assertFalse(self.h.authenticate_board('b','y'*64))
  self.assertNotIn(replacement,Path(self.path).read_bytes().decode('latin1'))
 def test_legacy_ui_receives_usable_text_help(self):
  self.a.menus=False;output=self.do(self.a,'/help 3');self.assertIn('PRIVATE MESSAGES / SAFETY',output);self.assertIn('/pm Amy',output);self.assertNotIn('UI |',output)
 def test_ignore_report_durable_and_no_network_escalation(self):
  self.do(self.a,'/report b/2 repeated harassment');self.assertIn('repeated harassment',self.h.admin('reports'));self.assertIn('Unknown',self.do(self.a,'/mod a/1'))
  self.do(self.a,'/create public lounge | Topic | Memo');self.h.disconnect(self.a);self.assertIn('lounge',self.h.public)
  self.assertNotIn('Network Staff',self.h.community.badges(self.a.id))

class NavigationTests(unittest.TestCase):
 def make(self):
  frames=[];s=Screen(frames.append,lambda line:style(line,True,'cp437'));sent=[];s.send=sent.append;return s,frames,sent
 def test_prompt_rows_pm_back_and_failed_lookup_draft(self):
  s,frames,sent=self.make();s.input(b'public draft');s.command(b'/pms');s.command(b'n');s.pm_pending='private retained';s.command(b'Amy')
  s.feed(b'UI | '+json.dumps(dict(type='pm_error',query='Amy',error='Ambiguous handle. Choose Amy@a or Amy@b')).encode())
  self.assertEqual(s.pm_pending,'private retained');self.assertIn('/pmopen Amy',sent);self.assertEqual(sent[-1],'/pmfind Amy')
  s.feed(b'UI | '+json.dumps(dict(type='pm_open',query='Amy',peer='b/2',name='Amy@b')).encode());self.assertEqual(sent[-1],'/pm b/2 private retained')
  s.input(b'private draft');s.escape_menu();self.assertEqual(s.view,'PMs');s.command(b'/back');self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft')
  self.assertNotIn(b'private retained',b'\n'.join(s.logs.get('#lobby',())))
  self.assertIn(b'\x1b[24;1H',frames[-1]);self.assertGreater(frames[-1].rfind(b'\x1b[25;1H'),frames[-1].rfind(b'\x1b[24;1H'))
 def test_new_operator_refresh_does_not_override_back(self):
  s,frames,sent=self.make();menu=dict(type='menu',view='Room',title='Controls',lines=['#lobby','Owner: peer','Operators','  peer','Member'],choices=[]);s.feed(b'UI | '+json.dumps(menu).encode())
  s.feed(b'UI | '+json.dumps(dict(type='room',room='#lobby',operator=True)).encode());self.assertEqual(sent[-1],'/room');s.back(True);menu['choices']=[dict(key='M',command='/mode +m')];s.feed(b'UI | '+json.dumps(menu).encode());self.assertEqual(s.view,'#lobby')
 def test_room_controls_show_live_owner_and_operators(self):
  s,frames,sent=self.make();s.feed(b'UI | '+json.dumps(dict(type='menu',view='Room',title='Controls',lines=['#lobby | -m','Owner: old','Room operators:','  old','X Transfer owner (owner only)','Safety'],choices=[dict(key='X',command='/owner ',edit=True)])).encode())
  s.feed(b'UI | '+json.dumps(dict(type='room',room='#lobby',owner='b/2',operators=['a/1'],you_owner=False)).encode());self.assertIn(b'Owner: b/2',frames[-1]);self.assertNotIn(b'Owner: old',frames[-1]);self.assertNotIn(b'X Transfer owner',frames[-1]);s.menu_choice('x');self.assertEqual(sent,[])
 def test_unjoined_switch_preserves_destination_and_draft(self):
  s,frames,sent=self.make();s.input(b'public draft');s.switch_view('#unknown-private');self.assertEqual(s.room,'#lobby');self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft');self.assertEqual(sent,[])
 def test_revoked_room_name_is_removed_from_pm_navigation(self):
  s,frames,sent=self.make();s.feed(b'CHANNELS | focus #secret | #lobby #secret');s.command(b'/pms');s.feed(b'CHANNELS | focus #lobby | #lobby');self.assertEqual(s.pm_return,'#lobby');self.assertNotIn(b'#secret',frames[-1])
 def test_lookup_does_not_override_back_or_settings(self):
  s,frames,sent=self.make();s.input(b'public draft');s.command(b'/pm Amy');s.command(b'/back')
  event=b'UI | '+json.dumps(dict(type='pm_open',query='Amy',peer='b/2',name='Amy@b')).encode();s.feed(event);self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft')
  s.command(b'/pm Amy');s.open_settings();s.feed(event);self.assertEqual(s.view,'Settings');s.finish_settings();self.assertEqual(s.view,'pm:b/2')
 def test_room_menu_toggle_uses_current_hub_mode(self):
  s,frames,sent=self.make();s.feed(b'UI | '+json.dumps(dict(type='menu',view='Room',title='Controls',lines=['#lobby | -m (open chat)'],choices=[dict(key='M',label='Toggle',command='/mode +m')])).encode())
  s.feed(b'UI | '+json.dumps(dict(type='room',room='#lobby',moderated=True)).encode());s.menu_choice('M');self.assertEqual(sent[-1],'/mode -m');self.assertIn(b'+m (voice required)',frames[-1])
 def test_direct_pm_returns_to_actual_channel(self):
  s,frames,sent=self.make();s.feed(b'CHANNELS | focus #retro | #lobby #retro');s.command(b'/pm b/2');self.assertEqual(s.pm_return,'#retro');s.command(b'/back');self.assertEqual(s.view,'#retro')
 def test_help_menu_does_not_consume_drafts_or_chat_and_wrap_rows(self):
  s,frames,sent=self.make();s.input(b'draft');s.feed(b'UI | '+json.dumps(dict(type='menu',view='Help',title='HELP',lines=['/rooms Browse rooms'],choices=[],page=1,pages=4)).encode())
  s.feed(b'<Amy@b> incoming');self.assertTrue(s.nav_key(ord('b')));self.assertEqual(s.typed,b'draft');self.assertNotIn(b'incoming',frames[-1]);self.assertEqual(s.unread['#lobby'],1);s.navigate(b'\x1b[6~');self.assertIn(b'incoming',frames[-1])
  s.command(b'/height 24');self.assertEqual(s.rows,24);self.assertNotIn(b'\x1b[25;',frames[-1])

class ArchiveTests(unittest.TestCase):
 def test_encryption_expiry_tamper_and_public_only(self):
  with tempfile.TemporaryDirectory() as root:
   key=Path(root)/'key';key.write_bytes(os.urandom(32));key.chmod(0o600);path=Path(root)/'archive';a=PublicArchive(path,key)
   now=int(time.time());a.record('lobby','a/1','encrypted-sentinel',now)
   self.assertNotIn(b'encrypted-sentinel',path.read_bytes());self.assertIn('encrypted-sentinel',a.read(now=now))
   self.assertNotIn('encrypted-sentinel',a.read(now=now+86401));self.assertEqual(a.db.execute('SELECT count(*) FROM event').fetchone()[0],0)
   h=Hub({'a':'x'*64},audit=a);c=Caller('a/1','Alex@a',Writer());h.online[c.id]=c;h.community.remember(c)
   h.command(c,'public-sentinel');h.command(c,'/private secret');h.command(c,'private-excluded-sentinel');h.command(c,'/pm a/1 pm-excluded-sentinel')
   archived=a.read();self.assertIn('public-sentinel',archived);self.assertNotIn('private-excluded-sentinel',archived);self.assertNotIn('pm-excluded-sentinel',archived)
   identity,stamp,nonce,cipher=a.db.execute('SELECT * FROM event LIMIT 1').fetchone()
   a.db.execute('UPDATE event SET ciphertext=? WHERE id=?',(bytes([cipher[0]^1])+cipher[1:],identity));a.db.commit()
   with self.assertRaises(Exception):a.read()
   h.stats.close();a.db.close()

class BoardSetupTests(unittest.TestCase):
 def test_caller_cannot_bootstrap_by_handle_and_key_stays_private(self):
  from board_setup import configure
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as root:
   path=Path(root)/'board.json';settings=dict(board='test',host='127.0.0.1',sysop_level=99);path.write_text(json.dumps(settings));path.chmod(0o600)
   fields=['']*30;fields[9]='Sysop';fields[14]='10'
   with self.assertRaises(ValueError):configure(path,settings,fields)
   fields[14]='99'
   with patch('board_setup.os.isatty',return_value=True),patch('board_setup.getpass.getpass',return_value='x'*64),patch('builtins.print'):
    configured=configure(path,settings,fields)
   self.assertEqual(configured['token'],'x'*64);self.assertEqual(path.stat().st_mode&0o777,0o600)
   path.chmod(0o644)
   with self.assertRaises(ValueError):configure(path,settings,fields)
