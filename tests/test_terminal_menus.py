import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'doors/stdio'))
from screen import Screen,CSI
from door import display

class TerminalMenuTests(unittest.TestCase):
 def make(self):
  frames=[];sent=[];s=Screen(frames.append,lambda line:display(line,True,'cp437'));s.send=sent.append
  return s,frames,sent
 def event(self,s,**data):s.feed(b'UI | '+json.dumps(data).encode())
 def test_staged_save_cancel_reset_and_waiting_traffic(self):
  s,frames,sent=self.make();s.feed(b'<Ada@lab> old view anchor');s.input(b'room draft')
  s.command(b'/settings');s.settings_key(ord('2'))
  self.assertEqual(s.layout,'switchboard');self.assertEqual(s.menu_stage,'corner-booth');self.assertEqual(sent,[])
  s.feed(b'<Ada@lab> incoming during menu');self.event(s,type='pm',peer='lab/2',name='Bea@lab',text='private menu proof',direction='in')
  self.assertNotIn(b'incoming during menu',frames[-1]);self.assertNotIn(b'private menu proof',frames[-1]);self.assertEqual(s.unread['#lobby'],1);self.assertEqual(s.unread['pm:lab/2'],1)
  s.settings_key(ord('s'));self.assertEqual(sent,['/settings layout corner-booth sidebar show']);self.assertEqual(s.view,'Settings')
  self.event(s,type='preference',layout='corner-booth');self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'room draft')
  self.assertIn(b'old view anchor',b''.join(s.transcript(55)));self.assertNotIn(b'incoming during menu',b''.join(s.transcript(55)))
  s.navigate(b'\x1b[6~');self.assertIn(b'incoming during menu',b''.join(s.transcript(55)))
  s.switch_view('pm:lab/2');s.input(b'private draft');s.open_settings();s.settings_key(ord('3'));s.escape_menu()
  self.assertEqual(s.layout,'corner-booth');self.assertEqual(s.view,'pm:lab/2');self.assertEqual(s.typed,b'private draft');self.assertEqual(s.command(b'reply'),b'/pm lab/2 reply')
  s.open_settings();s.settings_key(ord('r'));self.assertEqual(s.menu_stage,'switchboard');self.assertEqual(s.layout,'corner-booth')
  s.menu_selection=4;s.activate_settings();self.event(s,type='preference',layout='switchboard');self.assertEqual(s.layout,'switchboard');self.assertEqual(s.view,'pm:lab/2')
 def test_roster_is_temporary_not_transcript_spam(self):
  s,frames,sent=self.make();s.feed(b'<Ada@lab> public chat')
  for _ in range(3):
   for line in (b'ROOM ROSTER | #lobby | 1 here | page 1/1',b'  Ada@lab (lab/1)',b'  Online | idle 00m 01s',b'TYPE | #lobby | Message'):
    s.feed(line)
  self.assertEqual(list(s.logs['#lobby']),[b'<Ada@lab> public chat']);self.assertTrue(s.roster_visible);self.assertIn(b'idle 00m 01s',frames[-1])
  s.escape_menu();self.assertFalse(s.roster_visible)
 def test_settings_tab_returns_last_chat_through_pm_list(self):
  s,frames,sent=self.make();s.input(b'channel draft');s.cycle();self.assertEqual(s.view,'PMs');s.cycle();self.assertEqual(s.view,'#lobby');s.command(b'/settings');self.assertEqual(s.view,'Settings')
  s.escape_menu();self.assertEqual(s.view,'#lobby');self.assertEqual(s.typed,b'channel draft')
 def test_legacy_pm_stays_in_private_list(self):
  s,frames,sent=self.make();s.feed(b'[PM from Old@lab] legacy-private-proof');self.assertNotIn(b'legacy-private-proof',frames[-1])
  s.switch_view('PMs');self.assertIn(b'legacy-private-proof',frames[-1])
 def test_scrolling_model_retains_pm_recipient_without_painting(self):
  s,frames,sent=self.make();s.command(b'/pm lab/2');s.silent=True;count=len(frames)
  self.event(s,type='pm',peer='lab/2',name='Bea@lab',text='private scroll proof',direction='in')
  self.assertEqual(len(frames),count);self.assertEqual(s.fallback_command(b'reply'),b'/pm lab/2 reply')
  s.fallback_command(b'/switch lobby');self.assertEqual(s.fallback_command(b'public'),b'public')
 def test_board_attribution_is_not_a_mention(self):
  s,frames,sent=self.make();s.layout='corner-booth';s.feed(b'* Nova@lab joined #lobby.')
  self.assertNotIn(b'\x1b[0;41;1;37m',b''.join(s.transcript(55)))
  s.feed(b'<Ada@lab> Hello @Nova');self.assertIn(b'\x1b[0;41;1;37m',b''.join(s.transcript(55)))
 def test_pm_submission_captures_recipient_before_async_view_change(self):
  s,frames,sent=self.make();s.command(b'/pm lab/2');s.input(b'private draft')
  line=s.key_input(13,None);s.switch_view('#lobby')
  self.assertEqual(line,b'/pm lab/2 private draft');self.assertEqual(s.command(line),line)
 def test_deferred_redraw_uses_latest_state(self):
  s,frames,sent=self.make();pending=[];s.schedule=lambda:pending.append(True)
  for c in b'draft':s.key_input(c,None)
  self.assertFalse(frames);self.assertTrue(pending)
  with s.lock:s._draw()
  self.assertIn(b'draft',frames[-1]);self.assertEqual(s.typed,b'draft')
 def test_preference_status_does_not_enter_chat(self):
  s,frames,sent=self.make();s.feed(b'SETTINGS | Layout: switchboard | /settings reset')
  self.assertFalse(s.logs.get('#lobby'));self.assertFalse(s.unread)
 def test_private_revocation_while_settings_open_drops_its_snapshot(self):
  s,frames,sent=self.make();s.feed(b'CHANNELS | focus #secret | #lobby #secret');s.feed(b'<Ada@lab> secret snapshot');s.input(b'secret draft');s.open_settings()
  s.feed(b'CHANNELS | focus #lobby | #lobby');self.assertNotIn(b'#secret',frames[-1]);s.finish_settings()
  self.assertEqual(s.view,'#lobby');self.assertNotIn(b'secret snapshot',frames[-1]);self.assertNotIn('#secret',s.drafts)
 def test_palettes_borders_and_colored_wrapping_are_bounded(self):
  s,frames,sent=self.make()
  for layout in ('switchboard','corner-booth','night-shift'):
   s.layout=layout;s.feed(b'<Nova@lab> {cyan}colored{reset} @Ada https://example.invalid/'+b'x'*180);s.feed(b'* Nova waves '+b'word '*20)
   self.assertTrue(all(len(CSI.sub(b'',row))<=55 for row in s.transcript(55)))
   self.assertNotIn(b'48;5;',frames[-1]);self.assertIn(b'\xc4',frames[-1]);self.assertIn(b'\x1b[0;37m',frames[-1])
  s.command(b'/borders ascii');self.assertNotIn(b'\xc4',frames[-1]);s.open_settings();self.assertIn(b'COLOR PREVIEW',frames[-1]);self.assertNotIn(b'IN ROOM',frames[-1])

if __name__=='__main__':unittest.main()

class HubPresenceTests(unittest.TestCase):
 def test_ghost_and_afk_metadata_are_public_room_scoped(self):
  sys.path.insert(0,str(Path(__file__).parents[1]/'hub'))
  from hub import Hub,Caller
  from test_social import Writer
  h=Hub({'lab':'test'});self.addCleanup(h.stats.close)
  a=Caller('lab/1','Ada@lab',Writer());b=Caller('lab/2','Bea@lab',Writer());h.online={a.id:a,b.id:b}
  for c in (a,b):h.community.remember(c);c.ui=True
  h.command(b,'/afk test note');h.room_info()
  info=json.loads([m for m in a.writer.messages if m.startswith('UI | ') and '"type": "room"' in m][-1][5:])
  self.assertTrue(next(p for p in info['members'] if p['id']==b.id)['away'])
  h.command(b,'/ghost');h.online.pop(b.id);h.room_info()
  info=json.loads([m for m in a.writer.messages if m.startswith('UI | ') and '"type": "room"' in m][-1][5:])
  self.assertTrue(next(p for p in info['members'] if p['id']==b.id)['ghost'])
  h.command(a,'/private secret');h.room_info()
  info=json.loads([m for m in a.writer.messages if m.startswith('UI | ') and '"type": "room"' in m][-1][5:])
  self.assertNotIn(b.id,[p['id'] for p in info['members']])
