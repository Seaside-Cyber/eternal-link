import sys,json,tempfile,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parents[1]/'hub'),str(Path(__file__).parents[1]/'doors/stdio')]
from hub import Caller,Hub
from test_social import Writer
from screen import Screen,CSI
from door import display

class LayoutTests(unittest.TestCase):
 def test_preferences_authenticated_identity_and_restart(self):
  with tempfile.TemporaryDirectory() as d:
   p=str(Path(d)/'db');h=Hub({'a':'x','b':'y'},p)
   a=Caller('a/1','Same@a',Writer());b=Caller('b/1','Same@b',Writer());a.ui=b.ui=True
   h.preference(a);self.assertIn('switchboard',a.writer.messages[-2])
   for choice in ('corner-booth','night-shift','switchboard'):
    h.command(a,'/settings layout '+choice);self.assertIn(choice,a.writer.messages[-2])
   h.command(a,'/settings layout night-shift');h.stats.close();h=Hub({'a':'x','b':'y'},p)
   h.preference(a);self.assertIn('night-shift',a.writer.messages[-2]);h.preference(b);self.assertIn('switchboard',b.writer.messages[-2])
   h.command(a,'/settings reset');self.assertIn('switchboard',a.writer.messages[-2]);h.stats.close()
 def test_drafts_wrapping_and_pm_isolation_in_every_layout(self):
  for layout in ('switchboard','corner-booth','night-shift'):
   s=Screen(lambda _:None,lambda v:display(v,True,'cp437'));s.layout=layout
   s.input(b'draft lobby');s.joined=['#lobby','#retro'];s.cycle();s.input(b'draft retro');s.cycle(True)
   self.assertEqual(bytes(s.typed),b'draft lobby')
   s.feed(b'<VeryLongHandle@board> {cyan}Words stay aligned{reset} '+b'https://example.org/'+b'x'*180)
   s.feed(b'* Nova high-fives Rook '+b'word '*30)
   rows=s.transcript(55 if layout=='switchboard' else 58)
   self.assertTrue(all(len(CSI.sub(b'',r))<=(55 if layout=='switchboard' else 58) for r in rows))
   event=dict(type='pm',peer='b/2',name='Nova@b',text='private sentinel',direction='in')
   s.feed(b'UI | '+json.dumps(event).encode());self.assertEqual(s.unread['pm:b/2'],1)
   self.assertNotIn(b'private sentinel',b''.join(s.logs.get('#lobby',[])))
   s.command(b'/pms');s.command(b'1');self.assertEqual(s.command(b'reply'),b'/pm b/2 reply');self.assertEqual(s.unread['pm:b/2'],0)
   s.switch_view('#lobby');self.assertEqual(bytes(s.typed),b'draft lobby')
 def test_pm_authorization_and_third_caller(self):
  h=Hub({'a':'x','b':'y'});cs=[Caller('a/1','Ada@a',Writer()),Caller('b/2','Bea@b',Writer()),Caller('b/3','Third@b',Writer())]
  for c in cs:c.ui=True;h.online[c.id]=c
  h.command(cs[0],'/pm b/2 private sentinel')
  self.assertIn('private sentinel',cs[1].writer.messages[-1]);self.assertFalse(cs[2].writer.messages)
  self.assertEqual(h.stats.execute('SELECT count(*) FROM room_chat').fetchone()[0],0)
  h.stats.close()
