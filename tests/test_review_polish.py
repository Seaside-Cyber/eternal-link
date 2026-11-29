"""Regression checks for final review geometry and live permission feedback."""
import json,re,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'doors/stdio'))
from screen import Screen,CSI
from door import display

class ReviewPolishTests(unittest.TestCase):
 def make(self):
  frames=[];s=Screen(frames.append,lambda text:display(text,True,'cp437'));return s,frames
 def event(self,s,**event):s.feed(b'UI | '+json.dumps(event).encode())
 def row(self,frame,number):
  return b''.join(CSI.sub(b'',m[3]) for m in re.finditer(rb'\x1b\[(\d+);(\d+)H(.*?)(?=\x1b\[\d+;\d+H|$)',frame,re.S) if int(m[1])==number)
 def test_night_memo_fills_two_rows_without_covering_chat_or_input(self):
  for height in (24,25):
   s,frames=self.make();s.rows=height;s.layout='night-shift';s.input(b'keep draft')
   self.event(s,type='room',room='#lobby',memo='A'*78+' Second memo line.')
   for i in range(30):s.feed(f'<Amy@lab> chat-{i}'.encode())
   frame=frames[-1]
   self.assertIn(b'chat-29',self.row(frame,height-5))
   self.assertIn(b'PINNED MEMO',self.row(frame,height-4))
   self.assertIn(b'A'*78,self.row(frame,height-3))
   self.assertIn(b'Second memo line.',self.row(frame,height-2))
   self.assertIn(b'/help',self.row(frame,height-1))
   self.assertIn(b'#lobby > keep draft',self.row(frame,height))
 def test_authority_changes_clear_only_the_focused_room_notice(self):
  s,frames=self.make();self.event(s,type='menu',view='Room',title='ROOM CONTROLS',lines=['#lobby','Owner: lab/1','Operators'],choices=[])
  self.event(s,type='room',room='#lobby',owner='lab/1',operator=False,you_owner=False)
  s.nav_error='Old permission denial';self.event(s,type='room',room='#lobby',owner='lab/1',operator=True,you_owner=False)
  self.assertEqual(s.nav_error,'');self.assertNotIn(b'Old permission denial',frames[-1])
  s.nav_error='Current command error';self.event(s,type='room',room='#lobby',owner='lab/1',operator=True,you_owner=False,members=[])
  self.assertEqual(s.nav_error,'Current command error')
  self.event(s,type='room',room='#retro',owner='lab/2',operator=False,you_owner=False)
  self.assertEqual(s.nav_error,'Current command error')
  s.command(b'/pm lab/2');s.nav_error='Recipient unavailable';self.event(s,type='room',room='#lobby',owner='lab/2',operator=False,you_owner=False)
  self.assertEqual(s.nav_error,'Recipient unavailable')

 def test_room_moderation_notices_remain_distinct_from_social_actions(self):
  s,frames=self.make()
  for text in (b'* Nova@lab transferred ownership to Amy@lab.',b'* Nova@lab set Amy@lab +o.',b'* Nova@lab kicked Amy@lab.',b'* Nova@lab banned Amy@lab.'):
   s.feed(text)
  s.feed(b'* Nova@lab waves hello.')
  rows=[CSI.sub(b'',row) for row in s.transcript(78)]
  self.assertTrue(any(row.startswith(b'! * Nova@lab transferred') for row in rows))
  self.assertTrue(any(row.startswith(b'! * Nova@lab set') for row in rows))
  self.assertTrue(any(re.match(rb'\d{2}:\d{2} \* Nova waves',row) for row in rows))
