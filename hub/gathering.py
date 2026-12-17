"""Public gathering assignments, board entry defaults and safe entry notices."""
import re

# Notices use the same portable markup as chat; never transport terminal controls.
EMOJI={'♥':':heart:','❤':':heart:','☺':':smile:','🙂':':smile:','😊':':smile:','★':':star:','⭐':':star:','♪':':music:','🎵':':music:','✓':':check:','✅':':check:','☕':'[coffee]','👋':'[wave]'}
def notice_text(text):
    text=re.sub(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)','',text)
    colors={0:'reset',1:'bold',4:'underline',22:'reset',24:'reset',30:'white',31:'red',32:'green',33:'yellow',34:'blue',35:'magenta',36:'cyan',37:'white',39:'reset',**dict(zip(range(90,98),('white','red','green','yellow','blue','magenta','cyan','white')))}
    def sgr(m):return ''.join('{'+colors[int(n)]+'}' for n in (m[1] or '0').split(';') if n.isdigit() and int(n) in colors)
    text=re.sub(r'\x1b\[([0-9;]*)m',sgr,text)
    text=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]|\x1b.', '',text)
    for symbol,replacement in EMOJI.items():text=text.replace(symbol,replacement)
    return re.sub('[^ -~]','',text).strip()[:240]

class GatheringMixin:
    def init_gathering(self):
        self.stats.executescript('''
          CREATE TABLE IF NOT EXISTS room_notice(room TEXT PRIMARY KEY, text TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS room_assignment(room TEXT PRIMARY KEY, board TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS board_default(board TEXT PRIMARY KEY, room TEXT NOT NULL);
        ''')
    def board_sysop(self,caller,board=None):
        return (board is None or caller.id.split('/')[0]==board) and self.stats.execute("SELECT 1 FROM board_role WHERE caller=? AND role='sysop'",(caller.id,)).fetchone() is not None
    def gathering_admin(self,caller):return self.community.operator(caller,{}) or self.board_sysop(caller)
    def board_room_operator(self,caller,room):
        row=self.stats.execute('SELECT board FROM room_assignment WHERE room=?',(room,)).fetchone()
        return bool(row and not self.banned(caller,room) and self.board_sysop(caller,row[0]))
    def initial_room(self,caller,parked):
        if parked and parked[0] in self.public and self.room_access(caller,parked[0]):return parked[0]
        row=self.stats.execute('SELECT room FROM board_default WHERE board=?',(caller.id.split('/')[0],)).fetchone()
        return row[0] if row and row[0] in self.public and self.room_access(caller,row[0]) else 'lobby'
    def entry_notice(self,caller):
        row=self.stats.execute('SELECT text FROM room_notice WHERE room=?',(caller.room,)).fetchone()
        text = row[0] if row else ''
        if caller.room == 'majormud' and not row:
            text = 'Looking for a party? Post your board, class, level and where you want to hunt. Ask about quests or share a tip for someone just starting out.'
        if text:
            caller.send('ROOM NOTICE | ' + notice_text(text))
        return bool(text)
    def gathering_command(self,caller,cmd,arg):
        if cmd=='/notice':
            if not arg:
                if not self.entry_notice(caller):caller.send('No room notice set. Room operators: /notice set TEXT')
                return True
            key,_,value=arg.partition(' ')
            # Authority is scoped to this room, including its assigned BBS Sysops.
            if not self.room_operator(caller,caller.room):
                caller.send('Room operator or authorized verified Sysop required for /notice.');return True
            if key not in {'set','clear'} or (key=='set' and not value) or (key=='clear' and value):caller.send('/notice | /notice set TEXT | /notice clear');return True
            text=notice_text(value) if key=='set' else ''
            with self.stats:self.stats.execute('INSERT INTO room_notice VALUES(?,?) ON CONFLICT(room) DO UPDATE SET text=excluded.text',(caller.room,text))
            caller.send('Room notice '+('saved. Shown on next entry; /notice previews it.' if text else 'cleared.'));return True
        if cmd=='/defaultroom':
            board=caller.id.split('/')[0]
            if not self.board_sysop(caller) and not self.community.operator(caller,{}):caller.send('Hub-verified Board Sysop or Network Staff required for /defaultroom.');return True
            if not arg:
                row=self.stats.execute('SELECT room FROM board_default WHERE board=?',(board,)).fetchone()
                caller.send('Board default ('+board+'): #'+(row[0] if row else 'lobby')+' | /defaultroom #ROOM | /defaultroom clear');return True
            name=arg.lower().lstrip('#')
            if name=='clear':
                with self.stats:self.stats.execute('DELETE FROM board_default WHERE board=?',(board,))
            elif name in self.public and self.room_access(caller,name):
                with self.stats:self.stats.execute('INSERT INTO board_default VALUES(?,?) ON CONFLICT(board) DO UPDATE SET room=excluded.room',(board,name))
            else:caller.send('Choose an accessible public room. Only your own board default can be changed.');return True
            caller.send('Default saved for '+board+'. Fresh entries only; ghost resume takes priority.');return True
        if cmd=='/gathering':
            if not self.gathering_admin(caller):caller.send('Verified Board Sysop or Network Staff required for gathering assignments.');return True
            parts=arg.split()
            if len(parts)<2:caller.send('/gathering #ROOM board BOARD | user BOARD/ID | clear (assignment only)');return True
            room,kind=parts[:2];room=room.lstrip('#').lower()
            row=self.stats.execute('SELECT owner FROM room_policy WHERE room=?',(room,)).fetchone()
            if room not in self.public or not row or not row[0]:caller.send('Create a persistent public room first: /create public NAME | TOPIC | MEMO');return True
            # A board sysop can assign a room they manage, only to their own board.
            if not self.room_operator(caller,room):caller.send('Room authority required to change this assignment.');return True
            if kind=='clear' and len(parts)==2:
                with self.stats:self.stats.execute('DELETE FROM room_assignment WHERE room=?',(room,))
                caller.send('Board gathering assignment cleared; ownership retained.');self.room_info();return True
            if len(parts)!=3:caller.send('Use board BOARD, user BOARD/ID, or clear.');return True
            if kind=='board':
                board=parts[2]
                if not self.board_enabled(board) or (not self.community.operator(caller,{}) and board!=caller.id.split('/')[0]):caller.send('Only your own enabled board may be assigned.');return True
                with self.stats:self.stats.execute('INSERT INTO room_assignment VALUES(?,?) ON CONFLICT(room) DO UPDATE SET board=excluded.board',(room,board))
            elif kind=='user':
                target=self.community.resolve(caller,parts[2])
                if not target:return True
                with self.stats:
                    self.stats.execute('UPDATE room_policy SET owner=? WHERE room=?',(target,room))
                    self.stats.execute('DELETE FROM room_assignment WHERE room=?',(room,))
                self.acl(room,target,'invited',1)
            else:caller.send('Use board BOARD, user BOARD/ID, or clear.');return True
            caller.send('Public gathering assignment saved. Board default is separate: /defaultroom #ROOM.');self.room_info();return True
        return False
