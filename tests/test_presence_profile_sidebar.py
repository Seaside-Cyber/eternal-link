"""Authenticated presence/profile/appearance state and client draft boundaries."""
import asyncio,json,time,unittest
import test_caller_flow as helpers
import test_hub_protocol as protocol

class PresenceHub(unittest.TestCase):
 setUp=helpers.CallerFlow.setUp
 add=helpers.CallerFlow.add
 do=helpers.CallerFlow.do
 def event(self,c,kind):return next(json.loads(m[5:]) for m in reversed(c.writer.messages) if m.startswith('UI | ') and json.loads(m[5:])['type']==kind)
 def test_status_and_afk_independent_toggle_empty_enter_and_speech_return(self):
  self.do(self.a,'/status Playing LORD');self.do(self.a,'/afk Coffee');self.assertEqual(self.a.status,'Playing LORD');self.assertIsNotNone(self.a.away)
  self.do(self.a,'');self.assertIsNotNone(self.a.away);self.do(self.b,'inbound');self.assertIsNotNone(self.a.away)
  self.do(self.a,'/afk');self.assertIsNone(self.a.away);self.assertEqual(self.a.status,'Playing LORD')
  self.do(self.a,'/afk');self.do(self.a,'first completed line');self.assertIsNone(self.a.away);self.assertEqual(self.a.status,'Playing LORD')
  self.do(self.a,'/status -');self.assertEqual(self.a.status,'')
 def test_profile_editor_save_cancel_independent_locations_and_preserved_old_links(self):
  self.a.lounge_ui=True
  self.h.stats.execute("UPDATE caller_profile SET bio='Old bio',location='Old town',website='https://old.invalid',link='https://social.invalid' WHERE id=?",(self.a.id,));self.h.stats.commit()
  self.do(self.a,'/profile a/1');card=self.event(self.a,'menu')['profile'];self.assertTrue(card['choose_link']);self.assertEqual(card['bio'],'Old bio');self.assertEqual(card['legacy_location'],'Old town')
  self.do(self.a,'/profile edit');self.do(self.a,'/profile edit bio New staged bio');self.do(self.a,'/profile cancel');self.assertEqual(self.event(self.a,'menu')['profile']['bio'],'Old bio')
  for field,value in [('city','Norfolk'),('region','Virginia'),('country','US'),('link_choice','social')]:self.do(self.a,'/profile edit '+field+' '+value)
  self.do(self.a,'/profile save');card=self.event(self.a,'menu')['profile'];self.assertEqual((card['city'],card['region'],card['country'],card['url']),('Norfolk','Virginia','US','https://social.invalid'))
  self.do(self.a,'/profile city -');card=self.event(self.a,'menu')['profile'];self.assertEqual(card['city'],'');self.assertEqual(card['country'],'US')
  before=self.h.stats.execute('SELECT website,link,location FROM caller_profile WHERE id=?',(self.a.id,)).fetchone();self.assertEqual(before,('https://old.invalid','https://social.invalid','Old town'))
  self.h.stats.close();self.h=helpers.Hub({'a':'x'*64,'b':'y'*64},self.path);self.a=self.add('a/1','Alex@a');self.a.lounge_ui=True;self.do(self.a,'/profile a/1');self.assertEqual(self.event(self.a,'menu')['profile']['country'],'US')
 def test_profile_editor_ownership_url_validation_and_status_sync(self):
  self.a.lounge_ui=True;self.do(self.a,'/profile b/2');self.assertFalse(self.event(self.a,'menu')['profile']['own'])
  self.do(self.a,'/profile edit b/2 malicious');self.assertEqual(self.h.stats.execute('SELECT bio FROM caller_profile WHERE id=?',(self.b.id,)).fetchone()[0],'')
  self.assertIn('HTTPS',self.do(self.a,'/profile edit public_link javascript:bad'))
  self.do(self.a,'/profile edit status Reading');self.do(self.a,'/profile save');self.assertEqual(self.a.status,'Reading');self.assertEqual(self.event(self.a,'self')['status'],'Reading')
 def test_sidebar_layout_atomic_preferences_persist_and_default(self):
  self.do(self.a,'/settings');self.assertTrue(self.event(self.a,'preference')['sidebar']);self.do(self.a,'/sidebar');self.assertFalse(self.event(self.a,'preference')['sidebar'])
  self.do(self.a,'/settings layout night-shift');self.assertFalse(self.event(self.a,'preference')['sidebar'])
  self.do(self.a,'/settings layout corner-booth sidebar show');e=self.event(self.a,'preference');self.assertEqual((e['layout'],e['sidebar']),('corner-booth',True))
  self.do(self.a,'/sidebar hide');self.h.stats.close();self.h=helpers.Hub({'a':'x'*64,'b':'y'*64},self.path);self.a=self.add('a/1','Alex@a');self.do(self.a,'/settings');self.assertFalse(self.event(self.a,'preference')['sidebar']);self.do(self.a,'/settings reset');self.assertTrue(self.event(self.a,'preference')['sidebar'])
 def test_ghost_lease_expires_without_deleting_resume_cursor(self):
  self.do(self.a,'public before ghost');self.do(self.a,'/ghost');saved=self.h.stats.execute('SELECT room,cursor,rooms FROM ghost WHERE caller=?',(self.a.id,)).fetchone();self.assertIsNotNone(saved)
  self.h.stats.execute('UPDATE ghost SET presence_until=? WHERE caller=?',(int(time.time())-1,self.a.id));self.h.stats.commit();self.h.expire_presence()
  self.assertEqual(self.h.stats.execute('SELECT room,cursor,rooms FROM ghost WHERE caller=?',(self.a.id,)).fetchone(),saved);self.assertEqual(self.h.stats.execute('SELECT presence_until FROM ghost WHERE caller=?',(self.a.id,)).fetchone()[0],0)
  self.assertEqual(self.h.social.resume(self.a,self.h.public),saved[:2])

class PresenceTerminal(unittest.TestCase):
 make=helpers.NavigationTests.make
 def event(self,s,**d):s.feed(b'UI | '+json.dumps(d).encode())
 def test_first_printable_clears_afk_once_but_explicit_toggle_and_empty_enter_do_not(self):
  s,frames,sent=self.make();self.event(s,type='self',id='a/1',status='Playing LORD',away=True);self.assertIn(b'[AFK] STATUS: Playing LORD',frames[-1]);s.key_input(13,0);self.assertEqual(sent,[])
  s.key_input(ord('h'),13);s.key_input(ord('i'),ord('h'));self.assertEqual(sent,['/active']);self.assertEqual(s.typed,b'hi')
  s.typed.clear();sent.clear();s.auto_return_pending=False
  for c in b'/afk':s.key_input(c,0)
  self.assertEqual(sent,[])
 def test_sidebar_preserves_draft_view_unread_and_history_snapshot_rewraps_all_themes(self):
  for layout in ('switchboard','corner-booth','night-shift'):
   s,frames,sent=self.make();s.layout=layout;s.feed(b'<Nova@b> '+b'x'*180);s.review_view='#lobby';s.review_source=list(s.logs['#lobby']);s.typed[:]=b'keep draft';s.unread['#retro']=3
   anchor=s.review_source;s.command(b'/sidebar');self.assertEqual(sent,['/sidebar']);self.event(s,type='preference',layout=layout,sidebar=False)
   self.assertIs(s.review_source,anchor);self.assertEqual(s.typed,b'keep draft');self.assertEqual(s.unread['#retro'],3);self.assertNotIn(b'IN ROOM',frames[-1]);self.assertNotIn(b'PINNED MEMO',frames[-1]);self.assertIn(b'x'*64,frames[-1])
   self.event(s,type='preference',layout=layout,sidebar=True);self.assertIn(b'IN ROOM',frames[-1]);self.assertIs(s.review_source,anchor);self.assertEqual(s.typed,b'keep draft')
 def test_topbar_long_status_preserves_title_layout_and_afk(self):
  s,frames,sent=self.make();self.event(s,type='self',id='a/1',status='long '*30,away=True)
  frame=frames[-1];self.assertIn(b' ETERNAL LINK',frame);self.assertIn(b'[AFK]',frame);self.assertIn(b'...',frame);self.assertIn(b'SWITCHBOARD',frame)
  self.event(s,type='self',id='a/1',status='Playing LORD',away=False);self.assertNotIn(b'[AFK]',frames[-1]);self.assertIn(b'STATUS: Playing LORD',frames[-1])
 def test_settings_stages_sidebar_and_cancel_preserves_saved_choice(self):
  s,frames,sent=self.make();s.open_settings();s.settings_key(ord('h'));self.assertFalse(s.menu_sidebar);self.assertTrue(s.sidebar);s.finish_settings();self.assertTrue(s.sidebar)
  s.open_settings();s.settings_key(ord('h'));s.save_settings(False);self.assertEqual(sent[-1],'/settings layout switchboard sidebar hide');self.event(s,type='preference',layout='switchboard',sidebar=False);self.assertFalse(s.sidebar);self.assertEqual(s.view,'#lobby')

class PresenceRegressions(unittest.TestCase):
 make=helpers.NavigationTests.make
 def test_denied_status_visible_without_discarding_frozen_transcript(self):
  s,frames,sent=self.make();s.feed(b'<Amy@b> anchor');s.review_view='#lobby';s.review_source=list(s.logs['#lobby']);anchor=s.review_source;s.typed[:]=b'keep';s.feed(b'Hub-verified Board Sysop or Network Staff required for /linkstatus.')
  self.assertIn(b'Hub-verified Board Sysop',frames[-1]);self.assertIs(s.review_source,anchor);self.assertEqual(s.typed,b'keep')
 def test_plain_profile_edit_prefix_and_readonly_enter(self):
  s,frames,sent=self.make();s.view='ProfileEdit';s.typed[:]=b'/profile edit country ';self.assertEqual(s.fallback_command(b'US'),b'/profile edit country US');self.assertEqual(s.typed,b'')
  s.view='Profile';self.assertIsNone(s.fallback_command(b''));self.assertEqual(s.view,'#lobby')

class SidebarPMAnchor(unittest.TestCase):
 make=helpers.NavigationTests.make
 def test_toggle_from_pm_restores_public_anchor_unread_and_draft(self):
  s,frames,sent=self.make();s.feed(b'<Amy@b> old anchor');s.typed[:]=b'public draft';s.cycle();s.feed(b'<Amy@b> new while in PMs');s.feed(b'UI | '+json.dumps(dict(type='preference',layout='switchboard',sidebar=False)).encode());s.cycle()
  self.assertEqual(s.typed,b'public draft');self.assertEqual(s.unread['#lobby'],1);self.assertNotIn(b'new while in PMs',frames[-1]);self.assertIn(b'New +1',frames[-1]);s.navigate(b'\x1b[6~');self.assertIn(b'new while in PMs',frames[-1])

class GhostControl(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=protocol.ProtocolTests.asyncSetUp
 asyncTearDown=protocol.ProtocolTests.asyncTearDown
 async def control(self,board,uid,action,token):
  r,w=await asyncio.open_connection('127.0.0.1',self.port);self.writers.append(w);w.write(json.dumps(dict(board=board,user=uid,alias='Caller',token=token,presence_action=action)).encode()+b'\n');await w.drain();return await r.readline()
 async def test_control_requires_board_key_does_not_count_as_caller_and_preserves_saved_state(self):
  h=self.hub;c=protocol.module.Caller('v10-lab/42','Caller@v10-lab',helpers.Writer());h.community.remember(c);h.social.park(c,h.public)
  row=h.stats.execute('SELECT room,cursor FROM ghost WHERE caller=?',(c.id,)).fetchone()
  self.assertIn(b'failed',await self.control('v10-lab','42','end','wrong'));self.assertGreater(h.stats.execute('SELECT presence_until FROM ghost WHERE caller=?',(c.id,)).fetchone()[0],0)
  self.assertIn(b'updated',await self.control('v10-lab','42','end',self.tokens['v10-lab']));self.assertEqual(h.stats.execute('SELECT presence_until FROM ghost WHERE caller=?',(c.id,)).fetchone()[0],0);self.assertEqual(h.stats.execute('SELECT room,cursor FROM ghost WHERE caller=?',(c.id,)).fetchone(),row);self.assertEqual(h.online,{})
  await self.control('v10-lab','42','touch',self.tokens['v10-lab']);self.assertEqual(h.stats.execute('SELECT presence_until FROM ghost WHERE caller=?',(c.id,)).fetchone()[0],0)
