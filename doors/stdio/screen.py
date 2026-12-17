"""80x25 ANSI lounge with room buffers, optional windows and stable input."""
from collections import deque
import re
import threading
import textwrap
import json
import time
import unicodedata
from terminal_menu import MenuMixin, palette, BODY, RESET, locked

CSI = re.compile(rb'\x1b\[[0-?]*[ -/]*[@-~]')
ART = (
 '##### ##### ##### ####  #   #  ###  #    ',
 '#       #   #     #   # ##  # #   # #    ',
 '####    #   ####  ####  # # # ##### #    ',
 '#       #   #     # #   #  ## #   # #    ',
 '#####   #   ##### #  ## #   # #   # #####',
 '        L I N K  /  NETWORK LOUNGE       ',
 '       Good company. Across boards.      ',
)
PUBLIC_VIEWS = {'#lobby', '#retro', '#ansi', '#doors', '#irc'}


from navigation import NavigationMixin

class Screen(MenuMixin, NavigationMixin):
    def __init__(self, output, formatter, encoding=lambda: "cp437", *, rows=25):
        self.output, self.formatter, self.encoding = output, formatter, encoding
        self.lock = threading.RLock()
        self.logs = {}
        self.room, self.typed = '#lobby', bytearray()
        self.joined = ['#lobby']
        self.other = None
        self.windowed = False
        self.panels = {}
        self.panel = ['Shared room canvas', '/canvas put X Y GLYPH']
        self.game = False
        self.canvases = {}
        self.tables = {}
        self.game_details = {}
        self.game_hands = {}
        self.panel_choice = 'auto'
        self.capture_room = None
        self.capture = 0
        self.canvas = []
        self.sidebar=True;self.away=False;self.status='';self.self_id='';self.auto_return_pending=False
        self.layout='switchboard'
        self.view='#lobby'
        self.drafts={}
        self.unread={}
        self.conversations={}
        self.meta={}
        self.stamps={}
        self.send=lambda line: None
        self.silent=False
        self.schedule=None
        self.available_rows = rows
        self.rows = rows
        self.init_menu()
        self.init_navigation()

    def row(self, number, content):
        return f'\x1b[{number};1H\x1b[2K'.encode() + content

    def room_lines(self, room, width):
        rows=[]
        encoding="utf-8" if self.encoding()=="utf8" else "cp437"
        for line in self.logs.get(room,()):
            # Style first, then wrap visible characters. ANSI sequences and inline
            # color/symbol tokens must never be cut at a window boundary.
            styled=self.formatter(line).decode(encoding,"replace")
            tokens=re.findall(r"\x1b\[[0-?]*[ -/]*[@-~]|[^\x1b]",styled)
            glyphs=[];active=[]
            for token in tokens:
                if token.startswith("\x1b["):
                    if token.endswith('m'):
                        if token in {"\x1b[0m","\x1b[m"}:active=[]
                        else:active.append(token)
                else:
                    glyphs.append((token,tuple(active)))
            visible=''.join(char for char,_ in glyphs)
            chunks=textwrap.wrap(visible,width,replace_whitespace=False,drop_whitespace=False,
                                 expand_tabs=False,break_on_hyphens=False) or ['']
            offset=0
            for chunk in chunks:
                current=[];previous=None
                for char,attributes in glyphs[offset:offset+len(chunk)]:
                    if attributes!=previous:
                        current.append("\x1b[0m"+''.join(attributes));previous=attributes
                    current.append(char)
                rows.append((''.join(current)+"\x1b[0m").encode(encoding,"replace"))
                offset+=len(chunk)
        return rows[-13:]

    def switch_view(self, view):
        with self.lock:
            view_unread=self.unread.get(view,0)
            if view.startswith('#') and view not in self.joined:
                self.feed(b'Join that room first with /join ROOM. Current view and draft kept.');return
            if view=='Settings':self.open_settings();return
            if self.view=='PMNew' and view!='PMNew':self.pm_query='';self.pm_deferred=None
            if (view in {'PMs','PMNew'} or view.startswith('pm:')) and self.view not in {'PMs','PMNew','Settings'} and not self.view.startswith('pm:'):self.pm_return=self.last_public
            if view=='PMs':self.pm_page=1
            if self.view.startswith(('#','pm:')):
                self.last_chat=self.view;self.last_chat_source=list(self.source(self.view))
            self.roster_visible=False;self.review_source=None;self.review_view=None
            if self.view==self.last_public:self.public_anchors[self.view]=list(self.source(self.view))
            self.drafts[self.view]=bytes(self.typed)
            self.view=view
            if view.startswith('#') and (view in PUBLIC_VIEWS or self.meta.get(view,{}).get('public')):self.last_public=view
            if view=='PMs' or view.startswith('pm:'):self.last_pm=view
            if view.startswith(('#','pm:')):self.last_chat=view;self.last_chat_source=None
            self.typed[:]=self.drafts.get(view,b'')
            self.unread[view]=0
            if view.startswith('#'):
                self.room=view
                if self.sidebar_anchor==view:
                    self.review_view=view;self.review_source=self.public_anchors.get(view,list(self.logs.get(view,())));self.unread[view]=view_unread;self.sidebar_anchor=None
                self.send('/switch '+view[1:])
            self.draw()

    @locked
    def cycle(self, reverse=False):
        if self.view=='Settings':
            if not self.menu_saving:self.menu_selection=(self.menu_selection+(-1 if reverse else 1))%7;self.draw()
            return
        if self.view in self.menus or self.view in {'PMNew','RoomCreate'}:return
        self.roster_visible=False
        if self.view.startswith('#'):self.switch_view(self.last_pm)
        else:self.switch_view(self.last_public if self.last_public in self.joined else '#lobby')

    @locked
    def command(self, line):
        text=line.decode('ascii')
        if self.view.startswith('#'):self.nav_error=''
        if text=='/sidebar' or text in {'/sidebar hide','/sidebar show'}:self.send(text);return None
        if text=='/settings':
            self.open_settings();return None
        if self.view=='Settings':
            if text in {'save','/save','s'}:self.save_settings(False)
            elif text in {'cancel','/cancel','c'}:self.finish_settings()
            elif text in {'reset','/settings reset','r'}:self.menu_stage='switchboard';self.menu_sidebar=True;self.draw()
            elif text.startswith('/settings layout '):
                value=text[17:]
                if value in ('switchboard','corner-booth','night-shift'):self.menu_stage=value;self.draw()
            return None
        if self.nav_command(text):return None
        if not text.startswith(('/help','/linkstatus')):self.live()
        self.roster_visible=False
        if text in {'/borders ascii','/borders cp437'}:self.ascii_borders=text.endswith('ascii');self.draw();return None
        if text=='/pms':self.switch_view('PMs');return None
        if text=='/panel' or text.startswith('/panel '):
            choice=text[7:] if text.startswith('/panel ') else 'auto'
            if choice in {'auto','canvas','blackjack','off'}:
                self.panel_choice=choice;self.windows(choice!='off')
            else:self.feed(b'Panels: /panel auto|canvas|blackjack|off')
            return None
        if text.startswith('/switch '):
            self.switch_view('#'+text.split(' ',1)[1].lstrip('#'));return None
        if self.view.startswith('pm:') and not text.startswith('/'):
            if text:self.pending_out[self.view[3:]]=text.encode()
            return ('/pm '+self.view[3:]+' '+text).encode() if text else None
        return line

    def fallback_command(self,line):
        """Retain PM routing while full-screen painting is disabled."""
        with self.lock:
            if not line and time.monotonic()<self.readonly_enter_until:return None
            if not line and self.view in {'Help','LinkStatus','Roster','Profile'}:
                self.readonly_enter_until=time.monotonic()+.25;self.back(True);return None
            if self.view=='ProfileEdit' and self.typed and not line.startswith(b'/'):
                value=bytes(self.typed)+line;self.typed.clear();return value
            if line in {b'/back'} or line.startswith((b'/pm ',b'/pmfind',b'/switch ')) or line==b'/pms' or (self.view.startswith('pm:') or self.view in {'PMs','PMNew','RoomCreate'} or self.view in self.menus) and not line.startswith(b'/'):
                return self.command(line)
            return line

    def transcript(self, width, view=None):
        view=self.view if view is None else view
        source=self.source(view)
        p=self.palette()
        rows=[]
        aliases = [member['name'].rsplit('@', 1)[0].lower()
                   for member in self.meta.get(view, {}).get('members', [])]
        for raw in source:
            if self.windowed and view.startswith('#') and raw.startswith((b'TABLE | ',b'BLACKJACK | Your cards:')):continue
            line=raw.lstrip() if raw.startswith(b'    ') else raw
            match=re.match(rb'^<([^>]+)> (.*)$',line)
            stamp=self.stamps.get(id(raw),'     ')
            if match:
                qualified = match[1].decode()
                handle = qualified.rsplit('@', 1)[0]
                if aliases.count(handle.lower()) > 1:
                    handle = qualified
                if len(handle) > 9:
                    for n, part in enumerate(textwrap.wrap(handle, width - 6)):
                        time_prefix = p['clock'] + stamp.encode() + RESET + b' ' if n == 0 else b' ' * 6
                        rows.append(time_prefix + p['handle'] + self.enc(part) + RESET)
                    plain_prefix = ' ' * 6
                    prefix = b' ' * 6
                else:
                    plain_prefix = f'{stamp} {handle:<9} '
                    prefix = p['clock'] + stamp.encode() + RESET + b' ' + p['handle'] + self.enc(f'{handle:<9}') + RESET + b' '
                body=match[2]
            elif line.startswith(b'* ') and not re.search(rb' joined #| left[.#]| set #| set .*[-+][vo]| transferred ownership to | kicked | banned ',line):
                plain_prefix=stamp+' * ';prefix=p['clock']+stamp.encode()+RESET+p['action']+b' * ';body=re.sub(rb'^(.+?)@[a-z0-9-]+ ',rb'\1 ',line[2:])
            else:
                plain_prefix='! ';prefix=p['notice']+b'! ';body=line
            # Reuse the styled cell wrapper at the actual message-column width.
            key='__wrap';saved=self.logs.get(key)
            self.logs[key]=[b'* '+body] if line.startswith(b'* ') else [b'<_> '+body] if match else [body]
            original=self.formatter
            from message_style import style
            base=p['action'] if plain_prefix.endswith('* ') else BODY if match else p['notice']
            body=re.sub(rb'(?<![A-Za-z0-9_])@[A-Za-z0-9_/-]+',lambda m:p['mention']+m[0]+RESET+base,body)
            self.logs[key]=[b'* '+body] if line.startswith(b'* ') else [b'<_> '+body] if match else [body]
            self.formatter=lambda value: base+style(value[2:] if value.startswith(b'* ') else value[4:] if value.startswith(b'<_> ') else value,True,self.encoding())
            wrapped=self.room_lines(key,max(1,width-len(plain_prefix)))
            self.formatter=original
            if saved is None:self.logs.pop(key,None)
            else:self.logs[key]=saved
            for n,part in enumerate(wrapped):
                rows.append((prefix if n==0 else b' '*len(plain_prefix))+part+RESET)
        return rows

    def draw(self):
        with self.lock:
            if not self.silent:
                if self.schedule:self.schedule()
                else:self._draw()

    def key_input(self,char,previous):
        """Edit a draft atomically with view changes and preference replies."""
        with self.lock:
            if char in (10,13) and time.monotonic()<self.readonly_enter_until:return None
            if char==10 and previous==13:return None
            if self.swallow_enter:
                if time.monotonic()<self.exit_guard:return None
                self.swallow_enter=False
                if char in (10,13):return None
            if 32<=char<=126 and self.away and not self.auto_return_pending and self.view.startswith(('#','pm:')) and char!=47 and not bytes(self.typed).startswith(b'/'):
                self.auto_return_pending=True;self.send('/active')
            if char==9:self.cycle();return None
            if self.nav_key(char):return None
            if self.view=='Settings':
                if char!=10 or previous!=13:self.settings_key(char)
                return None
            if self.roster_visible:
                if char in (10,13):
                    if char!=10 or previous!=13:self.send('')
                    return None
                self.roster_visible=False
            if (32<=char<=126 or char in (10,13)) and char!=47 and not bytes(self.typed).startswith(b'/'):self.live()
            if char in (10,13):
                value=bytes(self.typed);self.typed.clear();self.draw()
                if self.view.startswith('pm:') and value and not value.startswith(b'/'):
                    self.pending_out[self.view[3:]]=value
                    return b'/pm '+self.view[3:].encode()+b' '+value
                return value
            if char==21:self.typed.clear()
            elif char in (8,127) and self.typed:self.typed.pop()
            elif 32<=char<=126 and len(self.typed)<300:self.typed.append(char)
            self.draw();return None

    def _draw(self):
        return self.paint_chat()

    def legacy_windows(self):
        accent=self.palette()['accent']
        parts=[b'\x1b[0m\x1b[?7l']
        def put(y,x,value):parts.append(f'\x1b[{y};{x}H'.encode()+value+b'\x1b[0m')
        for y in range(1,self.rows+1):parts.append(self.row(y,b'\x1b[0m'))
        self.paint_title(put,self.palette())
        meta=self.meta.get(self.room,{})
        self.paint_header(put,self.palette(),meta)
        table=self.tables.get(self.room,[])
        game=self.panel_choice=='blackjack' or (self.panel_choice=='auto' and len(table)>3)
        title=('BLACKJACK / ' if game else 'ROOM CANVAS / ')+self.room
        put(4,1,accent+('+- '+title+' '+'-'*max(0,74-len(title))+'+').encode())
        for y in range(5,12):put(y,1,accent+b'|');put(y,79,accent+b'|')
        put(12,1,accent+('+'+'-'*77+'+').encode())
        if game:
            put(5,3,accent+self.game_hands.get(self.room,'Take a seat: /blackjack join 10. Play points only.').encode()[:74])
            members={m['id']:m['name'] for m in meta.get('members',[])}
            for i,line in enumerate(table[2:-1][:4]):
                account,_,cards=line.partition(':')
                put(6+i,3,b'\x1b[37m'+(members.get(account,account)+':'+cards).encode()[:74])
            put(10,3,accent+b'/blackjack hit   /blackjack stand   /blackjack leave')
            put(11,3,b'\x1b[0;37m'+self.game_details.get(self.room,'/blackjack points | Chat stays live below. No cash value.').encode()[:74])
        else:
            canvas=self.canvases.get(self.room,['|'+' '*24+'|']*6)
            for i in range(6):
                put(5+i,3,accent+ART[i].encode());put(5+i,46,accent+canvas[i].encode())
            put(11,3,b'\x1b[90mShared public art | /canvas put X Y GLYPH | /panel blackjack')
        other=self.other if self.other in self.joined and self.other!=self.room else next((room for room in self.joined if room!=self.room),None)
        put(13,1,accent+(self.room+' [typing here]').encode()[:36])
        if other:put(13,41,accent+f'{other} +{self.unread.get(other,0)}'.encode()[:37])
        left=self.transcript(36 if other else 78,self.room)[-8:]
        right=self.transcript(37,other)[-8:] if other else []
        for i in range(8):
            if i>=8-len(left):put(14+i,1,left[i-(8-len(left))])
            if other:
                put(14+i,39,accent+b'|')
                if i>=8-len(right):put(14+i,41,right[i-(8-len(right))])
        for i,line in enumerate(textwrap.wrap('PINNED MEMO '+meta.get('memo',''),79)[:1]):put(22+i,1,accent+line.encode())
        self.footer(put,self.hint())
        prefix=self.room.encode()+b' > '
        put(self.rows,1,accent+prefix+b'\x1b[0m'+bytes(self.typed)[-max(1,80-len(prefix)):])
        self.output(b''.join(parts))

    def input(self, value):
        with self.lock:
            self.typed[:]=value
            self.draw()

    def windows(self, enabled=None, other=None):
        with self.lock:
            if enabled is not None:self.windowed=enabled
            if other is not None:
                candidate=other if other.startswith('#') else '#'+other
                if candidate not in self.joined or candidate==self.room:
                    self.feed(b'Choose another joined room: /join ROOM, then /window ROOM.');return
                self.other=candidate
            self.draw()

    def feed(self, message):
        with self.lock:
            line=message.rstrip(b'\r\n')
            if line.startswith(b'Hub-verified Board Sysop'):self.nav_error=line.decode('ascii')
            room=self.room
            if line.startswith(b'SETTINGS | ') or re.fullmatch(rb'Room: #[a-z0-9-]+',line):return
            if self.view in {'PMs','PMNew','Rooms','Room','RoomCreate','Help','LinkStatus','Roster','Profile','ProfileEdit'} and not line.startswith((b'UI | ',b'CHANNELS | ',b'TYPE | ',b'[ROOM ',b'<',b'* ',b'[PM ',b'Room: ',b'ROOM CANVAS | ',b'|',b'TABLE | ',b'ETERNAL LINK')):
                self.nav_error=line.decode('ascii','replace')
                if self.view=='RoomCreate' and len(self.create_values)>=4:self.create_values=[]
                self.draw();return
            if line.startswith(b'UI | '):
                event=json.loads(line[5:])
                if self.nav_event(event):return
                if event['type']=='self':
                    self.self_id=event['id'];self.status=event.get('status','');self.away=event.get('away',False)
                    if not self.away:self.auto_return_pending=False
                    card=self.menus.get('Profile',{}).get('profile',{})
                    if card.get('id')==self.self_id:
                        if not card.get('preview'):card['status']=self.status
                        card['away']=self.away
                elif event['type']=='preference':
                    prior_sidebar=self.sidebar;self.sidebar=event.get('sidebar',True)
                    if prior_sidebar!=self.sidebar and self.view in {'PMs','Settings'}:self.sidebar_anchor=self.last_public
                    self.layout=event['layout'] if event['layout'] in {'switchboard','corner-booth','night-shift'} else 'switchboard'
                    if self.view=='Settings' and self.menu_saving:
                        if self.layout==self.menu_stage and self.sidebar==self.menu_sidebar:self.finish_settings()
                        else:self.menu_saving=False;self.menu_error='Preference was not confirmed. Retry or cancel.'
                elif event['type']=='room':
                    prior=self.meta.get(event['room'],{})
                    if self.view=='Room' and event['room']==self.room and any(prior.get(key)!=event.get(key) for key in ('owner','operator','you_owner')):self.nav_error=''
                    self.meta[event['room']]=event
                    if event.get('public') and event['room']==self.room:self.last_public=event['room']
                elif event['type']=='pm':
                    key=event['peer'];view='pm:'+key
                    conv=self.conversations.setdefault(key,dict(name=event['name'],lines=deque(maxlen=80)))
                    raw=('<'+('You' if event['direction']=='out' else event['name'])+'> '+event['text']).encode()
                    if event['direction']=='out':self.pending_out.pop(key,None)
                    conv['lines'].append(raw);self.stamps[id(raw)]=time.strftime('%H:%M', time.gmtime())
                    if (self.view!=view or self.review_view==view) and event['direction']=='in':self.unread[view]=self.unread.get(view,0)+1
                self.draw();return
            # Legacy PM lines are isolated too; stable-ID replies require the opt-in event.
            if line.startswith((b'[PM from ',b'[PM to ')):
                self.logs.setdefault('PMs',deque(maxlen=80)).append(line);self.unread['PMs']=self.unread.get('PMs',0)+1
                self.draw();return
            match=re.match(rb'^\[ROOM (#[a-z0-9-]+)\] (.*)$',line)
            if match:
                room=match[1].decode();line=match[2]
            if line.startswith(b'ROOM ROSTER | '):
                self.roster_lines=[line];self.roster_capture=True;self.roster_visible=self.view!='Settings'
                page=re.search(rb'page (\d+)/(\d+)',line)
                if page:self.roster_page,self.roster_pages=map(int,page.groups())
                self.draw();return
            if self.roster_capture:
                if line.startswith(b'TYPE | '):self.roster_capture=False
                else:
                    if len(self.roster_lines)<24:self.roster_lines.append(line)
                    self.draw();return
            resumed=re.match(rb'^Ghost mode resumed in (#[a-z0-9-]+)\.$',line)
            if resumed:
                self.room=self.view=room=resumed[1].decode()
                if room not in self.joined:self.joined.append(room)
            if line.startswith(b'ETERNAL LINK'):
                self.output(b'\x1b[2J\x1b[H')
            elif line.startswith(b'CHANNELS | '):
                _,focus,joined=line.decode().split(' | ',2)
                self.joined=joined.split()
                newroom=focus.removeprefix('focus ')
                if (self.view.startswith('#') and self.view!=newroom) or self.view in {'Rooms','Room','RoomCreate'}:
                    if self.view in self.joined or self.view in PUBLIC_VIEWS:self.drafts[self.view]=bytes(self.typed)
                    self.view=newroom;self.typed[:]=self.drafts.get(newroom,b'')
                self.room=newroom
                if self.last_public not in self.joined:self.last_public=next((v for v in self.joined if v in PUBLIC_VIEWS or self.meta.get(v,{}).get('public')),'#lobby')
                if newroom in PUBLIC_VIEWS or self.meta.get(newroom,{}).get('public'):self.last_public=newroom
                if self.pm_return not in self.joined:self.pm_return=self.last_public
                if self.last_chat.startswith('#') and self.last_chat not in self.joined:self.last_chat=newroom;self.last_chat_source=None
                if self.review_view and self.review_view.startswith('#') and self.review_view not in self.joined:self.review_view=None;self.review_source=None
                if self.view=='Settings' and self.menu_return.startswith('#') and self.menu_return not in self.joined:
                    self.menu_return=newroom;self.menu_source=list(self.logs.get(newroom,()))
                # Revoked/private room buffers are removed with membership.
                self.logs={key:value for key,value in self.logs.items() if not key.startswith('#') or key in self.joined}
                self.panels={key:value for key,value in self.panels.items() if key in self.joined}
                for cache in (self.canvases,self.tables,self.game_details,self.game_hands,self.meta,self.unread):
                    for key in list(cache):
                        if key.startswith('#') and key not in self.joined:cache.pop(key,None)
                self.drafts={key:value for key,value in self.drafts.items() if not key.startswith('#') or key in self.joined or key in PUBLIC_VIEWS}
                if self.capture_room not in self.joined:self.capture=0;self.canvas=[];self.capture_room=None
                if self.other not in self.joined:self.other=None
                self.panel,self.game=self.panels.get(self.room,(['Room canvas'],False))
            elif line.startswith(b'TYPE | '):
                self.room=line.split(b' | ')[1].decode('ascii')
            elif line.startswith(b'ROOM CANVAS |'):
                self.capture,self.canvas,self.capture_room=6,[],room
            elif self.capture and len(line)==26 and line.startswith(b'|') and line.endswith(b'|') and room==self.capture_room:
                self.canvas.append(line.decode('ascii'));self.capture-=1
                if not self.capture:
                    self.canvases[room]=self.canvas[:]
                    self.panel=['Room canvas | '+room]+self.canvas;self.game=False
                    self.panels[room]=(self.panel,False)
            elif line.startswith(b'TABLE | '):
                panel=line.decode('ascii').split(' | ')[1:8]
                self.panels[room]=(panel,True)
                self.tables[room]=panel
                if len(panel)==3:self.game_hands.pop(room,None)
                if room==self.room:self.panel,self.game=panel,True
            else:
                self.capture=0
                if line.startswith(b'BLACKJACK | Your cards:'):self.game_hands[room]=line[12:].decode()[:200]
                elif line.startswith(b'BLACKJACK | '):
                    self.game_details[room]=line[12:].decode()[:200]
                    if line.startswith(b'BLACKJACK | Hand complete:'):self.game_hands.pop(room,None)
                elif line.startswith(b'* BLACKJACK '):self.game_details[room]=line[2:].decode()[:200]
                self.logs.setdefault(room,deque(maxlen=80)).append(line)
                self.stamps[id(line)]=time.strftime('%H:%M', time.gmtime())
                if len(self.stamps)>4096:self.stamps.pop(next(iter(self.stamps)))
                if (self.view!=room or self.review_view==room) and line.startswith((b'<',b'* ')):self.unread[room]=self.unread.get(room,0)+1
            if self.menu_saving and line==b'Please slow down.':self.menu_saving=False;self.menu_error='Save not accepted yet. Retry or cancel.'
            self.draw()

    def close(self):
        self.output(b'\x1b[0m\x1b[r\x1b[?7h\x1b[25;1H\r\n')
