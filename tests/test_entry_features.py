"""Room entry policy, profile staging and running-artifact metadata boundaries."""
import json,time,unittest,asyncio
import test_caller_flow as helpers
import test_hub_protocol as protocol
module=protocol.module
from gathering import notice_text

class EntryHub(unittest.TestCase):
 setUp=helpers.CallerFlow.setUp
 add=helpers.CallerFlow.add
 do=helpers.CallerFlow.do
 def menu(self,c):return next(json.loads(x[5:]) for x in reversed(c.writer.messages) if x.startswith('UI | ') and json.loads(x[5:])['type']=='menu')
 def test_profile_editor_preview_cancel_and_save(self):
  self.a.lounge_ui=self.a.entry_ui=True
  self.do(self.a,'/profile');e=self.menu(self.a);self.assertEqual(e['view'],'ProfileEdit');self.assertEqual({c['key'] for c in e['choices']},set('123456PSC'))
  self.do(self.a,'/profile edit bio A staged public bio');self.do(self.a,'/profile preview');e=self.menu(self.a);self.assertTrue(e['profile']['preview']);self.assertEqual(e['profile']['bio'],'A staged public bio')
  self.assertEqual(self.h.stats.execute('SELECT bio FROM caller_profile WHERE id=?',(self.a.id,)).fetchone()[0],'')
  self.assertIn('profile_done',self.do(self.a,'/profile cancel'));self.do(self.a,'/profile');self.do(self.a,'/profile edit status Reading');self.do(self.a,'/profile save');self.assertEqual(self.a.status,'Reading')
  self.do(self.a,'/profile Amy');e=self.menu(self.a);self.assertEqual(e['view'],'ProfileChoose');self.assertEqual({x['command'] for x in e['choices']},{'/profile a/3','/profile b/2'})
 def test_notices_permissions_once_per_entry_and_sanitizing(self):
  self.assertIn('required',self.do(self.b,'/notice set denied'))
  self.h.admin('mod a/1');self.do(self.a,'/notice set {cyan}Welcome{reset} :heart:');self.b.writer.messages.clear();self.h.entry_notice(self.b);self.assertEqual(sum('ROOM NOTICE |' in x for x in self.b.writer.messages),1)
  self.b.writer.messages.clear();self.h.move(self.b,'lobby');self.assertFalse(any('ROOM NOTICE' in x for x in self.b.writer.messages))
  self.h.move(self.b,'retro');self.h.move(self.b,'lobby');self.assertEqual(sum('ROOM NOTICE' in x for x in self.b.writer.messages),1)
  self.do(self.a,'/create public owned');self.assertIn('required',self.do(self.b,'/notice set denied'))
  self.h.move(self.b,'owned');self.h.admin('board-role b/2 sysop');self.assertIn('required',self.do(self.b,'/notice set denied'))
  self.assertEqual(notice_text('\x1b[31mHi\x1b[2J\x1b[?7h ♥\x1b]0;secret\x07'),'{red}Hi :heart:')
 def test_private_notice_stays_with_authorized_room_members(self):
  self.do(self.a,'/create invite hidden-entry');self.do(self.a,'/notice set private-notice-never-public')
  self.assertNotIn('private-notice-never-public',self.do(self.b,'/notice'));self.assertNotIn('hidden-entry',self.do(self.b,'/rooms'));self.assertIn('unavailable',self.do(self.b,'/join hidden-entry'));self.assertNotIn('private-notice-never-public',self.do(self.b,'/catchup'))
 def test_assignments_defaults_scope_bans_and_restart(self):
  self.do(self.a,'/create public gathering');self.assertIn('required',self.do(self.a,'/gathering gathering board a'))
  self.h.admin('board-role a/1 sysop');self.h.admin('board-role b/2 sysop');self.do(self.a,'/gathering gathering board a')
  self.h.admin('board-role a/3 sysop');self.assertTrue(self.h.room_operator(self.c,'gathering'));self.assertFalse(self.h.room_operator(self.b,'gathering'))
  self.assertIn('own',self.do(self.a,'/gathering gathering board b'));self.assertIn('required',self.do(self.b,'/gathering gathering board b'))
  self.do(self.a,'/defaultroom gathering');self.do(self.b,'/defaultroom retro');self.assertEqual(self.h.initial_room(self.a,None),'gathering');self.assertEqual(self.h.initial_room(self.b,None),'retro')
  self.assertEqual(self.h.initial_room(self.a,('ansi',12)),'ansi');self.h.acl('gathering',self.c.id,'banned',1);self.assertEqual(self.h.initial_room(self.c,None),'lobby');self.assertFalse(self.h.room_operator(self.c,'gathering'))
  self.assertIn('own board',self.do(self.b,'/defaultroom a gathering'));self.do(self.a,'/notice set Restart notice')
  self.h.stats.close();self.h=module.Hub({'a':'x'*64,'b':'y'*64},self.path);self.a=self.add('a/1','Alex@a');self.b=self.add('b/2','Amy@b');self.assertEqual(self.h.initial_room(self.a,None),'gathering');self.assertEqual(self.h.initial_room(self.b,None),'retro');self.assertTrue(self.h.board_room_operator(self.a,'gathering'));self.assertEqual(self.h.stats.execute('SELECT text FROM room_notice WHERE room=?',('gathering',)).fetchone()[0],'Restart notice')
  self.h.stats.execute("UPDATE room_policy SET access='invite' WHERE room='gathering'");self.assertEqual(self.h.initial_room(self.a,None),'lobby')
 def test_individual_assignment_uses_owner_identity_and_board_role_revocation_is_immediate(self):
  self.h.admin('board-role a/1 sysop');self.do(self.a,'/create public assigned');self.do(self.a,'/gathering assigned user b/2');self.assertTrue(self.h.room_operator(self.b,'assigned'));self.assertFalse(self.h.community.operator(self.b,{}));self.assertEqual(self.h.initial_room(self.b,None),'lobby')
  self.h.admin('mod a/1');self.do(self.a,'/gathering assigned board a');self.h.admin('board-role a/3 sysop');self.assertTrue(self.h.room_operator(self.c,'assigned'));self.h.admin('board-role a/3 none');self.assertFalse(self.h.room_operator(self.c,'assigned'))
  self.do(self.a,'/gathering assigned clear');self.assertIsNone(self.h.stats.execute("SELECT board FROM room_assignment WHERE room='assigned'").fetchone());self.assertTrue(self.h.room_operator(self.b,'assigned'));self.assertIn('assigned',self.h.public)
  self.h.stats.close();self.h=module.Hub({'a':'x'*64,'b':'y'*64},self.path);self.b=self.add('b/2','Amy@b');self.assertTrue(self.h.room_operator(self.b,'assigned'));self.assertEqual(self.h.initial_room(self.b,None),'lobby')
 def test_client_versions_unknown_for_old_and_absent_on_inactive_board(self):
  self.h.admin('board-role a/1 sysop');self.do(self.a,'/linkstatus');e=self.menu(self.a);self.assertEqual(e['dashboard']['client'],'Unknown')
  self.a.client_type='MajorBBS module';self.a.client_version='0.9.3';self.a.client_build='abcd';self.do(self.a,'/linkstatus');e=self.menu(self.a);self.assertEqual(e['dashboard']['client'],'MajorBBS module 0.9.3 [abcd]')
  del self.h.online[self.b.id];self.do(self.a,'/linkstatus');e=self.menu(self.a);b=next(b for b in e['dashboard']['boards'] if b['name']=='b');self.assertEqual(b['client_versions'],[]);self.assertEqual(b['state'],'Unknown')

class EntryTerminal(unittest.TestCase):
 make=helpers.NavigationTests.make
 def test_exact_cursor_footer_and_full_title_all_layouts(self):
  import pyte
  for layout in ('switchboard','corner-booth','night-shift'):
   s,frames,sent=self.make();s.layout=layout;s.status='Playing LORD';s.input(b'x'*220);s.feed(b'<Amy@b> inbound chat')
   terminal=pyte.Screen(80,25);pyte.Stream(terminal).feed(frames[-1].decode('cp437'));self.assertEqual((terminal.cursor.y,terminal.cursor.x),(24,79));self.assertTrue(terminal.display[0].startswith(' ETERNAL LINK | STATUS: Playing LORD'));self.assertEqual(terminal.display[0].rstrip()[-len(layout):],layout.upper().replace('-',' '));self.assertIn('/sidebar',terminal.display[23]);self.assertTrue(terminal.display[24].startswith('#lobby > '));self.assertNotIn('/help',terminal.display[24])
 def test_editor_preview_back_cancel_and_pm_origin_draft(self):
  s,frames,sent=self.make();s.input(b'public draft');s.cycle();s.input(b'private list draft');s.feed(b'UI | '+json.dumps(dict(type='menu',view='ProfileEdit',title='Editor',lines=[],choices=[])).encode());self.assertEqual(s.profile_return,'PMs')
  s.feed(b'UI | '+json.dumps(dict(type='menu',view='Profile',title='Preview',lines=[],choices=[],profile=dict(preview=True,id='a/1',name='Alex@a',board='a',away=False,bio='Staged',status='Staged status',session='1m',roles='None'))).encode());s.feed(b'UI | '+json.dumps(dict(type='self',id='a/1',status='Saved status',away=False)).encode());self.assertEqual(s.menus['Profile']['profile']['status'],'Staged status');s.back();self.assertEqual(sent[-1],'/profile edit')
  s.feed(b'UI | '+json.dumps(dict(type='profile_done')).encode());self.assertEqual(s.view,'PMs');self.assertEqual(s.typed,b'private list draft');s.cycle();self.assertEqual(s.typed,b'public draft')

class EntryProtocol(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=protocol.ProtocolTests.asyncSetUp
 asyncTearDown=protocol.ProtocolTests.asyncTearDown
 until=protocol.ProtocolTests.until
 async def login(self,board,**extra):
  r,w=await asyncio.open_connection('127.0.0.1',self.port);self.writers.append(w);w.write(json.dumps(dict(board=board,user='42',alias='Caller',token=self.tokens[board],**extra)).encode()+b'\n');await w.drain();return r,w
 async def test_utf8_notice_and_terminal_controls_are_normalized_over_tcp(self):
  r,w=await self.login('v10-lab');await self.until(r,b'ETERNAL LINK');self.hub.admin('mod v10-lab/42')
  w.write(('/notice set \x1b[1;36mWelcome ♥ 👋\x1b[2J\x1b[?7l\x1b]0;hidden\x07\n').encode('utf-8'));await w.drain();await self.until(r,b'Room notice saved.')
  stored=self.hub.stats.execute("SELECT text FROM room_notice WHERE room='lobby'").fetchone()[0];self.assertEqual(stored,'{bold}{cyan}Welcome :heart: [wave]');self.assertNotIn('\x1b',stored)
  w.write(b'/notice\n');await w.drain();line=await self.until(r,b'ROOM NOTICE |');self.assertIn(b'{bold}{cyan}Welcome :heart: [wave]',line);self.assertNotIn(b'\x1b',line)
 async def test_invalid_version_metadata_is_unknown(self):
  r,w=await self.login('v10-lab',client_type=None,client_version=None,client_build=['not-a-build'])
  await self.until(r,b'ETERNAL LINK');self.assertEqual(self.hub.client_label(self.hub.online['v10-lab/42']),'Unknown')
 async def test_initial_notice_default_ghost_priority_and_metadata(self):
  h=self.hub;h.stats.execute("INSERT INTO room_notice VALUES('retro','{cyan}Welcome :heart:')");h.stats.execute("INSERT INTO board_default VALUES('v10-lab','retro')");h.stats.commit()
  r,w=await self.login('v10-lab',client_type='MajorBBS module',client_version='0.9.3',client_build='lab1');await self.until(r,b'ROOM NOTICE | {cyan}Welcome');self.assertEqual(h.online['v10-lab/42'].room,'retro');self.assertEqual(h.online['v10-lab/42'].rooms,{'retro'});self.assertIn('lab1',h.client_label(h.online['v10-lab/42']))
  w.write(b'/ghost\n');await w.drain();await r.read();w.close();await w.wait_closed();h.stats.execute("UPDATE board_default SET room='ansi'");h.stats.commit();r,w=await self.login('v10-lab');await self.until(r,b'Ghost mode resumed in #retro');await self.until(r,b'ROOM NOTICE');self.assertEqual(h.online['v10-lab/42'].room,'retro')
