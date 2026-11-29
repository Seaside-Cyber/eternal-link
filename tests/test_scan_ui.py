"""Navigation, mention delivery and dashboard privacy regression gates."""
import json,re,unittest,time
import test_caller_flow as helpers
from screen import CSI

class ScanNavigation(unittest.TestCase):
 make=helpers.NavigationTests.make
 def event(self,s,**data):s.feed(b'UI | '+json.dumps(data).encode())
 def menu(self,s,view='Help',page=1):self.event(s,type='menu',view=view,title=view,lines=['Task'],choices=[],page=page,pages=3)
 def test_stable_id_lookup_labels_recipient_without_changing_destination(self):
  s,frames,sent=self.make();s.input(b'public draft');s.command(b'/pm b/2');s.input(b'private draft');self.assertIn('/pmopen b/2',sent)
  self.event(s,type='pm_open',query='b/2',peer='b/2',name='Amy@b');self.assertEqual(s.prompt(),'To Amy@b > ');self.assertEqual(s.typed,b'private draft')
  s.cycle();self.assertEqual(s.typed,b'public draft');self.event(s,type='pm_open',query='b/2',peer='b/2',name='Amy@b');self.assertEqual(s.view,'#lobby')
 def test_legacy_private_messages_survive_channel_state_refresh(self):
  s,frames,sent=self.make();s.feed(b'[PM from Amy@b] private retained');s.feed(b'CHANNELS | focus #lobby | #lobby');self.assertNotIn(b'private retained',frames[-1]);s.switch_view('PMs');self.assertIn(b'private retained',frames[-1])
 def test_tab_restores_last_pm_conversation_and_separate_drafts(self):
  s,frames,sent=self.make();s.input(b'public draft');s.cycle();self.assertEqual(s.view,'PMs')
  s.command(b'/pm b/2');s.input(b'private draft');s.cycle();self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft')
  s.cycle(True);self.assertEqual(s.view,'pm:b/2');self.assertEqual(s.typed,b'private draft')
  self.assertNotIn('Settings',s.view);self.assertFalse(any('private draft' in v for v in sent))
 def test_tab_uses_last_public_room_even_from_private_room(self):
  s,frames,sent=self.make();s.feed(b'CHANNELS | focus #lounge | #lobby #lounge #secret');self.event(s,type='room',room='#lounge',public=True)
  s.switch_view('#secret');s.cycle();s.cycle();self.assertEqual(s.view,'#lounge')
 def test_help_page_refresh_returns_public_and_retains_pm_draft(self):
  s,frames,sent=self.make();s.input(b'public draft');s.command(b'/pm b/2');s.input(b'private draft');self.menu(s)
  self.event(s,type='pm',peer='b/2',name='Amy@b',direction='in',text='new private message')
  s.feed(b'CHANNELS | focus #lobby | #lobby');self.assertEqual(s.view,'Help')
  self.menu(s,page=2);s.cycle();self.assertEqual(s.view,'Help');s.back()
  self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'public draft');self.assertNotIn(b'new private message',frames[-1]);self.assertEqual(s.unread['pm:b/2'],1)
  s.cycle();self.assertEqual(s.view,'pm:b/2');self.assertEqual(s.typed,b'private draft');self.assertIn(b'new private message',frames[-1])
 def test_revoked_private_overlay_source_never_appears_in_fallback_room(self):
  s,frames,sent=self.make();s.feed(b'CHANNELS | focus #secret | #lobby #secret');s.feed(b'<Amy@b> private old message');s.input(b'secret draft');self.menu(s)
  s.feed(b'CHANNELS | focus #lobby | #lobby');s.back();self.assertEqual(s.view,'#lobby');self.assertNotIn(b'private old message',frames[-1]);self.assertNotEqual(s.typed,b'secret draft')
 def test_room_transport_noise_removed_but_repeated_messages_retained(self):
  s,frames,sent=self.make()
  for _ in range(3):s.feed(b'Room: #lobby')
  for _ in range(2):s.feed(b'<Amy@b> same message')
  self.assertEqual(list(s.logs['#lobby']),[b'<Amy@b> same message']*2)
 def test_header_no_tabs_topic_line_or_today_and_reserved_rows(self):
  for height in (24,25):
   for layout in ('switchboard','corner-booth','night-shift'):
    s,frames,sent=self.make();s.rows=height;s.layout=layout;self.event(s,type='room',room='#lobby',topic='After hours '+('x'*100),memo='Be kind')
    s.input(b'z'*300)
    for n in range(35):s.feed(('<Amy@b> {cyan}hello{reset} @Nova https://example.invalid/'+('a'*145)).encode())
    frame=frames[-1];plain=CSI.sub(b'',frame);self.assertIn(b'[#lobby]: After hours',plain);self.assertIn(b'...',plain)
    for value in (b'TOPIC ',b'/ Today',b'PMs Settings'):self.assertNotIn(value,plain)
    self.assertNotIn(('\x1b['+str(height+1)+';').encode(),frame)
    for m in re.finditer(rb'\x1b\[(\d+);(\d+)H(.*?)(?=\x1b\[\d+;\d+H|$)',frame,re.S):
     row,col=int(m[1]),int(m[2]);self.assertLessEqual(col+len(CSI.sub(b'',m[3])),81)
     if row==height:self.assertNotIn(b'/help',m[3])
    self.assertEqual(s.typed,b'z'*300)
 def test_mention_highlight_only_token(self):
  s,frames,sent=self.make();s.feed(b'<Amy@b> before @Nova after');line=b''.join(s.transcript(78));color=s.palette()['mention']
  self.assertIn(color+b'@Nova\x1b[0m\x1b[1;37m',line);self.assertNotIn(color+b'before',line)

class ScanHub(unittest.TestCase):
 setUp=helpers.CallerFlow.setUp
 add=helpers.CallerFlow.add
 do=helpers.CallerFlow.do
 def event(self,c):return json.loads(next(m[5:] for m in c.writer.messages if m.startswith('UI | ')))
 def test_mention_inbox_without_duplicate_ui_alert_and_legacy_compatible(self):
  self.b.scan_ui=True
  for _ in range(2):self.do(self.a,'hello @b/2')
  self.assertEqual(sum(m=='<Alex@a> hello @b/2' for m in self.b.writer.messages),2)
  self.assertFalse(any(m.startswith('[MENTION]') for m in self.b.writer.messages))
  self.assertEqual(self.h.stats.execute('SELECT count(*) FROM mention WHERE recipient=?',(self.b.id,)).fetchone()[0],2)
  self.b.scan_ui=False;self.do(self.a,'legacy @b/2');self.assertTrue(any(m.startswith('[MENTION]') for m in self.b.writer.messages))
 def test_outside_room_mention_still_notifies(self):
  self.b.scan_ui=True;self.do(self.b,'/join retro');self.do(self.b,'/part lobby');self.b.writer.messages.clear();self.do(self.a,'hi @b/2')
  self.assertTrue(any(m.startswith('[MENTION]') for m in self.b.writer.messages));self.assertFalse(any(m.startswith('<Alex') for m in self.b.writer.messages))
 def test_status_authorization_pagination_counts_scope_and_no_secrets(self):
  self.h.boards.update({str(n):'z'*64 for n in range(5)})
  with self.h.stats:self.h.stats.executemany('INSERT INTO board_key VALUES(?,?,1)',[(str(n),'not-a-key') for n in range(5)])
  self.h.admin('board-role a/1 sysop');self.h.count(self.a,'session');self.h.count(self.a,'message');self.h.count(self.b,'session');self.h.count(self.b,'message')
  self.do(self.b,'/private secret');self.do(self.b,'confidential body');self.do(self.b,'/pm a/1 private direct')
  self.assertIn('required',self.do(self.c,'/linkstatus'));out=self.do(self.a,'/linkstatus');event=self.event(self.a)
  self.assertGreater(event['pages'],1);self.assertIn('Your board: 2',out);self.assertIn('Entries: 1 | Unique callers: 1',out);self.assertIn('UNKNOWN',out)
  self.assertEqual(len(event['lines']),15);self.assertTrue(any(c['key']=='R' for c in event['choices']))
  for n in range(1,event['pages']+1):
   out=self.do(self.a,'/linkstatus '+str(n));self.assertIn('HUB |',out);self.assertIn('ACTIVITY |',out)
   for secret in ('secret','confidential body','private direct','z'*64):self.assertNotIn(secret,out)
  self.h.admin('board-role a/1 none');self.assertIn('required',self.do(self.a,'/linkstatus'))
 def test_board_observation_persists_and_metadata_public_flag(self):
  self.h.count(self.a,'session');entry=self.h.stats.execute('SELECT last_entry FROM board_observation WHERE board=?',('a',)).fetchone()[0]
  self.assertRegex(entry,r'^\d{4}-\d{2}-\d{2} ');self.h.stats.close();self.h=helpers.Hub({'a':'x'*64,'b':'y'*64},self.path);self.assertEqual(entry,self.h.stats.execute('SELECT last_entry FROM board_observation WHERE board=?',('a',)).fetchone()[0]);self.a=self.add('a/1','Alex@a');self.b=self.add('b/2','Amy@b');self.h.room_info();self.assertTrue(json.loads(self.a.writer.messages[-1][5:])['public'])
  self.do(self.a,'/create invite hidden | topic | memo');self.h.room_info();self.assertFalse(json.loads(self.a.writer.messages[-1][5:])['public'])
