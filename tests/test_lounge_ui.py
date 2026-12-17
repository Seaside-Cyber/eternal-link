"""Footer, read-only screen keys, nickname grid, and authoritative roster data."""
import json,re,time,unittest
import test_caller_flow as helpers
from door import display, door_screen_rows
from screen import CSI, Screen

class LoungeTerminal(unittest.TestCase):
 make=helpers.NavigationTests.make
 def event(self,s,**d):s.feed(b'UI | '+json.dumps(d).encode())
 def menu(self,s,view='Help',page=1,pages=6):self.event(s,type='menu',view=view,title=view,lines=['OPEN        /settings opens the staged layout picker.'],choices=[dict(key=str(i),command='/help '+str(i)) for i in range(1,8)],page=page,pages=pages)
 def row(self,frame,num):return b''.join(m[3] for m in re.finditer(rb'\x1b\[(\d+);(\d+)H(.*?)(?=\x1b\[\d+;\d+H|$)',frame,re.S) if int(m[1])==num)
 def test_footer_background_and_reserved_rows_under_burst(self):
  for layout in ('switchboard','corner-booth','night-shift'):
   for height in (24,25):
    s,frames,sent=self.make();s.layout=layout;s.rows=height;s.input(b'draft'*60)
    for i in range(40):s.feed(f'<Nova@b> {{cyan}}burst {i}{{reset}} '.encode()+b'x'*200)
    footer=self.row(frames[-1],height-1);self.assertIn(b'\x1b[0;44;1;37m' if layout=='switchboard' else b'\x1b[0;41;1;37m' if layout=='corner-booth' else b'\x1b[0;41;1;33m',footer);self.assertEqual(len(CSI.sub(b'',footer)),80)
    self.assertIn(b'Tab PMs | Enter Roster',footer);prompt=CSI.sub(b'',self.row(frames[-1],height));self.assertTrue(prompt.startswith(b'#lobby > '));self.assertNotIn(b'/help',prompt)
    self.assertEqual(s.typed,b'draft'*60);self.assertNotIn(f'\x1b[{height+1};'.encode(),frames[-1])
 def test_roster_uses_readable_single_column_and_overflow(self):
  for layout in ('switchboard','corner-booth','night-shift'):
   for count in (1,2,16,17,24,40):
    s,frames,sent=self.make();s.layout=layout;members=[dict(name=f'Nick{i:02}@remote',board='remote',platform='Synchronet') for i in range(min(count,24))]
    self.event(s,type='room',room='#lobby',members=members,count=count,memo='Pinned welcome')
    text=CSI.sub(b'',frames[-1]);self.assertIn(b'Nick00',text);self.assertNotIn(b'Synchronet',text);self.assertNotIn(b'remote',text)
    self.assertEqual(b'Nick01' in CSI.sub(b'',self.row(frames[-1],7)),count>1)
    if count>8:self.assertIn(('+'+str(count-7)+' more').encode(),text);self.assertNotIn(b'Nick07',text)
    self.assertIn(b'PINNED MEMO',text)
   self.event(s,type='room',room='#lobby',members=[dict(name='VeryLongNickname@remote'),dict(name='OtherLongNickname@remote')],count=2)
   self.assertIn(b'VeryLongNickname',CSI.sub(b'',self.row(frames[-1],6)))
   self.assertIn(b'OtherLongNickname',CSI.sub(b'',self.row(frames[-1],7)))
 def test_door_screen_length_keeps_shortcuts_off_the_input_row(self):
  import pyte

  for report, expected in (('23', 23), ('24', 24), ('25', 25), ('50', 25), ('', 25), ('0', 25)):
   with self.subTest(report=report):
    self.assertEqual(door_screen_rows([''] * 20 + [report]), expected)
  self.assertEqual(door_screen_rows(None), 25)

  for height in (24, 25):
   with self.subTest(height=height):
    fields = [''] * 20 + [str(height)]
    frames = []
    screen = Screen(frames.append, lambda line: display(line, True), rows=door_screen_rows(fields))
    screen.input(b'private draft text')
    screen.feed(b'<Nova@local> incoming while typing')
    screen.nav_command('/height 25')
    terminal = pyte.Screen(80, height)
    pyte.Stream(terminal).feed(frames[-1].decode('cp437'))
    self.assertIn('/fun', terminal.display[-2])
    self.assertEqual(terminal.buffer[height - 2][20].bg, 'blue')
    self.assertEqual(terminal.display[-1].rstrip(), '#lobby > private draft text')
    self.assertTrue(all(terminal.buffer[height - 1][col].bg == 'default' for col in range(80)))
    self.assertEqual((terminal.cursor.y, terminal.cursor.x), (height - 1, len('#lobby > private draft text')))
 def test_enter_every_help_page_returns_public_without_send_or_roster(self):
  for page in range(1,8):
   s,frames,sent=self.make();s.feed(b'<Amy@b> anchor');s.input(b'public draft');s.cycle();s.command(b'/pm b/2');s.input(b'private draft');self.menu(s,page=page)
   self.assertNotIn(b'Help >',frames[-1]);self.assertIn(b'Enter  Back to chat',frames[-1]);s.feed(b'<Nova@b> after help');sent.clear()
   self.assertIsNone(s.key_input(13,0));self.assertIsNone(s.key_input(13,13));self.assertIsNone(s.key_input(10,13));self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft');self.assertEqual(sent,['/switch lobby']);self.assertFalse(s.roster_visible);self.assertNotIn(b'after help',frames[-1]);s.cycle();self.assertEqual(s.typed,b'private draft')
 def test_readonly_page_shortcuts_do_not_edit_public_draft(self):
  s,frames,sent=self.make();s.input(b'keep');self.menu(s);s.key_input(ord('5'),0);self.assertEqual(sent,['/help 5']);s.key_input(ord('q'),0);self.assertEqual(s.typed,b'');s.key_input(13,0);self.assertEqual(s.typed,b'keep')
 def test_status_refresh_same_page_and_no_prompt(self):
  s,frames,sent=self.make();s.input(b'keep');self.event(s,type='menu',view='LinkStatus',title='Status',lines=['Status'],choices=[dict(key='R',command='/linkstatus 2')],page=2,pages=3)
  s.key_input(ord('r'),0);self.assertEqual(sent,['/linkstatus 2']);self.assertEqual(s.view,'LinkStatus');self.assertNotIn(b'LinkStatus >',frames[-1]);s.key_input(13,0);self.assertEqual(s.typed,b'keep')

class LoungeHub(unittest.TestCase):
 setUp=helpers.CallerFlow.setUp
 add=helpers.CallerFlow.add
 do=helpers.CallerFlow.do
 def menu(self,c):return json.loads(next(m[5:] for m in c.writer.messages if m.startswith('UI | ')))
 def test_room_network_roster_metrics_and_profile_choices(self):
  self.a.lounge_ui=True;now=time.monotonic();self.b.session_started=now-125;self.b.last_activity=now-20;self.b.away='Coffee';self.b.away_since=now-50
  self.do(self.a,'/here');menu=self.menu(self.a);text='\n'.join(menu['lines']);self.assertIn('Session: 02m 05s',text);self.assertIn('Idle: 00m 20s',text);self.assertIn('Cumulative logged-on time: unavailable',text)
  self.assertTrue(any(c['command']=='/profile b/2' for c in menu['choices']))
  self.do(self.b,'/join retro');self.do(self.b,'/part lobby');self.do(self.a,'/here');self.assertNotIn('/profile b/2',json.dumps(self.menu(self.a)))
  self.do(self.a,'/who');self.assertIn('/profile b/2',json.dumps(self.menu(self.a)));self.assertIn('ONLINE NETWORK ROSTER',self.menu(self.a)['title'])
  self.do(self.a,'/profile b/2');card=self.menu(self.a)['profile'];self.assertEqual(card['board'],'b');self.assertEqual(card['session'],'02m 05s')
 def test_private_staff_roster_and_profiles_do_not_expose_restricted_names(self):
  self.c.lounge_ui=True;self.do(self.a,'/create invite supersecret | Hidden topic | Hidden memo');self.b.room='staff'
  output=self.do(self.c,'/who');self.assertNotIn('supersecret',output);self.assertNotIn('#staff',output);self.assertIn('(hidden)',output)
  output=self.do(self.c,'/profile a/1');self.assertNotIn('supersecret',output);self.assertNotIn('Hidden topic',output);self.assertIn('(hidden)',output)
 def test_dashboard_structured_counts_scope_authorization_and_zero_board(self):
  self.a.lounge_ui=True;self.h.admin('board-role a/1 sysop');self.h.admin('board-add unused');self.h.count(self.a,'session');self.h.count(self.b,'session');self.h.count(self.b,'message')
  self.do(self.a,'/linkstatus');menu=self.menu(self.a);d=menu['dashboard'];self.assertEqual((d['linked'],d['active'],d['own']),(2,3,2));self.assertEqual(d['messages'],0);self.assertEqual(d['entries'],1)
  offline=next(b for b in d['boards'] if b['name']=='unused');self.assertEqual((offline['state'],offline['active']),('Unknown',0));self.h.admin('board-role a/1 none');self.assertIn('required',self.do(self.a,'/linkstatus'))
