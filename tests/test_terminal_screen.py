import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'doors/stdio'))
from screen import Screen,CSI
import json
from door import display


class TerminalScreenTests(unittest.TestCase):
    def test_windows_keep_markup_atomic_prompt_stable_and_private_buffers_purged(self):
        output=[];screen=Screen(output.append,lambda line:display(line,True,'cp437'))
        screen.feed(b'CHANNELS | focus #retro | #lobby #retro #secret')
        screen.feed(b'<Ada@lab> {green}Long colorful message across a window boundary{reset} :heart:')
        screen.feed(b'[ROOM #lobby] <Bea@lab> {cyan}Lobby message{reset}')
        screen.windows(True,'lobby');screen.input(b'Unsent draft')
        rows=screen.room_lines('#retro',36)
        plain=CSI.sub(b'',b''.join(rows))
        self.assertIn(b'Long colorful message across a window boundary',plain)
        self.assertNotIn(b'{reset}',plain);self.assertIn(b'<3',plain)
        self.assertTrue(all(len(CSI.sub(b'',row))<=36 for row in rows))
        self.assertIn(b'#retro > \x1b[0mUnsent draft',output[-1])
        screen.feed(b'[ROOM #secret] private content')
        self.assertIn('#secret',screen.logs)
        screen.feed(b'CHANNELS | focus #retro | #lobby #retro')
        self.assertNotIn('#secret',screen.logs)

    def test_utf8_symbols_use_visible_columns(self):
        screen=Screen(lambda _:None,lambda line:display(line,True,'utf8'),lambda:'utf8')
        screen.feed(b'<x@lab> :heart: :star: {cyan}colored{reset}')
        rows=screen.room_lines('#lobby',12)
        for row in rows:
            self.assertLessEqual(len(CSI.sub(b'',row).decode('utf8')),12)
        self.assertIn('♥',CSI.sub(b'',b''.join(rows)).decode('utf8'))

    def test_panels_keep_two_rooms_chat_and_drafts_separate_from_pms(self):
        output=[];screen=Screen(output.append,lambda line:display(line,True,'cp437'))
        screen.feed(b'CHANNELS | focus #retro | #lobby #retro')
        screen.feed(b'ROOM CANVAS | #retro | 24 x 6')
        for _ in range(6):screen.feed(b'|'+b'canvas-proof'.ljust(24)+b'|')
        screen.feed(b'<Ada@lab> left chat proof')
        screen.feed(b'[ROOM #lobby] <Bea@lab> right chat proof')
        screen.command(b'/panel canvas');screen.input(b'Unsent draft')
        self.assertIn(b'canvas-proof',output[-1]);self.assertIn(b'left chat proof',output[-1]);self.assertIn(b'right chat proof',output[-1])
        screen.feed(b'TABLE | BLACKJACK / retro | Play points only | lab/1: 8 8 (16) | controls')
        screen.feed(b'BLACKJACK | Your cards: 8 8 (16); dealer shows 8.')
        screen.command(b'/panel blackjack')
        self.assertIn(b'Your cards: 8 8 (16)',output[-1]);self.assertEqual(screen.typed,b'Unsent draft')
        self.assertGreater(output[-1].rfind(b'\x1b[25;1H'),output[-1].rfind(b'\x1b[24;1H'))
        screen.feed(b'* BLACKJACK Other@lab: loss; public result proof')
        self.assertIn(b'Your cards: 8 8 (16)',output[-1]);self.assertIn(b'public result proof',output[-1])
        screen.feed(b'BLACKJACK | Hand complete: win. Balance 1000 play points.')
        self.assertNotIn('#retro',screen.game_hands)
        screen.feed(b'UI | '+json.dumps(dict(type='pm',peer='lab/2',name='Bea@lab',text='private-panel-sentinel',direction='in')).encode())
        self.assertNotIn(b'private-panel-sentinel',output[-1]);self.assertEqual(screen.unread['pm:lab/2'],1)
        screen.switch_view('pm:lab/2');self.assertIn(b'private-panel-sentinel',output[-1]);self.assertNotIn(b'ROOM CANVAS',output[-1])
        screen.switch_view('#retro');self.assertEqual(screen.typed,b'Unsent draft')

    def test_revoked_rooms_purge_panels_metadata_and_private_drafts(self):
        screen=Screen(lambda _:None,lambda line:display(line,True,'cp437'))
        screen.feed(b'CHANNELS | focus #secret | #lobby #secret')
        screen.input(b'private draft');screen.windows(True,'lobby')
        screen.feed(b'UI | '+json.dumps(dict(type='room',room='#secret',memo='private memo')).encode())
        screen.feed(b'TABLE | private table proof | private | secret/1: 9 | controls')
        screen.feed(b'ROOM CANVAS | #secret | 24 x 6')
        for _ in range(6):screen.feed(b'|'+b'private-art'.ljust(24)+b'|')
        screen.feed(b'CHANNELS | focus #lobby | #lobby')
        for cache in (screen.logs,screen.tables,screen.canvases,screen.drafts,screen.meta,screen.game_hands):self.assertNotIn('#secret',cache)
        self.assertEqual(screen.typed,b'');screen.windows(True,'secret');self.assertNotEqual(screen.other,'#secret')

    def test_ghost_catchup_focus_and_public_draft_after_reconnect(self):
        screen=Screen(lambda _:None,lambda line:display(line,True,'cp437'))
        screen.feed(b'Ghost mode resumed in #retro.')
        screen.feed(b'    <Ada@lab> missed public proof')
        screen.feed(b'CHANNELS | focus #retro | #lobby #retro')
        self.assertIn(b'    <Ada@lab> missed public proof',screen.logs['#retro'])
        screen.input(b'public recovery draft')
        screen.feed(b'CHANNELS | focus #lobby | #lobby')
        screen.feed(b'CHANNELS | focus #retro | #lobby #retro')
        self.assertEqual(screen.typed,b'public recovery draft')


if __name__=='__main__':unittest.main()
