"""Modal settings, temporary roster and 16-color ANSI chat chrome."""
import re
import time
import textwrap

LAYOUTS=('switchboard','corner-booth','night-shift')
RESET=b'\x1b[0m'
BODY=b'\x1b[1;37m'

def locked(method):
    def call(self,*args,**kwargs):
        with self.lock:return method(self,*args,**kwargs)
    return call

def palette(layout):
    if layout=='night-shift':
        return dict(border=b'\x1b[0;33m',bar=b'\x1b[0;41;1;33m',accent=b'\x1b[1;33m',handle=b'\x1b[1;33m',clock=b'\x1b[0;37m',action=b'\x1b[1;31m',notice=b'\x1b[0;33m',pm=b'\x1b[1;35m',mention=b'\x1b[0;41;1;37m')
    if layout=='corner-booth':
        return dict(border=b'\x1b[0;36m',bar=b'\x1b[0;46;30m',accent=b'\x1b[1;33m',handle=b'\x1b[1;36m',clock=b'\x1b[0;37m',action=b'\x1b[1;33m',notice=b'\x1b[0;36m',pm=b'\x1b[1;35m',mention=b'\x1b[0;41;1;37m')
    return dict(border=b'\x1b[1;34m',bar=b'\x1b[0;44;1;37m',accent=b'\x1b[1;36m',handle=b'\x1b[1;36m',clock=b'\x1b[0;37m',action=b'\x1b[1;32m',notice=b'\x1b[0;36m',pm=b'\x1b[1;35m',mention=b'\x1b[1;33m')

class MenuMixin:
    def init_menu(self):
        self.ascii_borders=False
        self.menu_return='#lobby';self.menu_stage='switchboard';self.menu_sidebar=True;self.menu_selection=0
        self.menu_saving=False;self.menu_started=0;self.menu_error='';self.menu_shortcut=False
        self.menu_input='';self.exit_guard=0
        self.swallow_enter=False;self.review_view=None;self.review_source=None;self.menu_source=None
        self.last_chat='#lobby';self.last_chat_source=None
        self.roster_lines=[];self.roster_capture=False;self.roster_visible=False;self.roster_page=1;self.roster_pages=1

    def enc(self,text):return text.encode('utf8' if self.encoding()=='utf8' else 'cp437','replace')
    def glyphs(self):return '+-+|+-+' if self.ascii_borders else '┌─┐│└─┘'
    def source(self,view):
        if self.review_view==view and self.review_source is not None:return self.review_source
        return self.conversations.get(view[3:],{}).get('lines',()) if view.startswith('pm:') else self.logs.get(view,())
    def live(self):
        self.review_source=None;self.review_view=None;self.unread[self.view]=0
    @locked
    def open_settings(self):
        if self.view=='Settings':return
        self.drafts[self.view]=bytes(self.typed)
        self.menu_return=self.last_chat if self.view=='PMs' else self.view
        self.menu_source=list(self.last_chat_source if self.view=='PMs' and self.last_chat_source is not None else self.source(self.menu_return));self.menu_stage=self.layout;self.menu_sidebar=self.sidebar;self.menu_selection=LAYOUTS.index(self.layout)
        self.menu_saving=False;self.menu_error='';self.roster_visible=False
        self.menu_input=''
        self.view='Settings';self.typed.clear();self.draw()
    @locked
    def finish_settings(self):
        target=self.menu_return
        if target.startswith('#') and target not in self.joined:target=self.room
        self.view=target;self.typed[:]=self.drafts.get(target,b'')
        if target==self.menu_return and self.unread.get(target,0):self.review_view=target;self.review_source=self.menu_source
        else:self.live()
        self.menu_source=None;self.menu_input='';self.menu_saving=False
        if self.menu_shortcut:self.swallow_enter=True;self.exit_guard=time.monotonic()+.2
        self.menu_shortcut=False;self.draw()
        if target=='PMNew' and self.pm_deferred:
            event=self.pm_deferred;self.pm_deferred=None;self.nav_event(event)
    @locked
    def settings_key(self,char):
        if self.menu_saving:return
        if self.menu_input or char==47:
            if char in (10,13):
                text=self.menu_input;self.menu_input='';self.command(text.encode())
            elif char in (8,127):self.menu_input=self.menu_input[:-1]
            elif 32<=char<=126 and len(self.menu_input)<64:self.menu_input+=chr(char)
            self.draw();return
        key=chr(char).lower()
        if key in '123':self.menu_stage=LAYOUTS[int(key)-1];self.menu_selection=int(key)-1
        elif key=='h':self.menu_sidebar=not self.menu_sidebar;self.menu_selection=3
        elif key=='r':self.menu_stage='switchboard';self.menu_sidebar=True;self.menu_selection=6
        elif key=='c':self.menu_shortcut=True;self.finish_settings();return
        elif key=='s':self.save_settings(True);return
        elif char in (10,13):self.activate_settings()
        self.draw()
    @locked
    def activate_settings(self):
        if self.menu_selection<3:self.menu_stage=LAYOUTS[self.menu_selection]
        elif self.menu_selection==3:self.menu_sidebar=not self.menu_sidebar
        elif self.menu_selection==4:self.save_settings(False)
        elif self.menu_selection==5:self.finish_settings()
        else:self.menu_stage='switchboard';self.menu_sidebar=True
    @locked
    def save_settings(self,shortcut):
        if self.menu_saving:return
        self.menu_saving=True;self.menu_shortcut=shortcut;self.menu_started=time.monotonic();self.menu_error=''
        self.send('/settings layout '+self.menu_stage+' sidebar '+('show' if self.menu_sidebar else 'hide'));self.draw()
    @locked
    def tick(self):
        if self.menu_saving and time.monotonic()-self.menu_started>8:
            self.menu_saving=False;self.menu_error='Save unconfirmed. Retry or cancel.';self.draw()
    @locked
    def escape_menu(self):
        if self.view=='Settings':
            if not self.menu_saving:self.finish_settings()
        elif self.roster_visible:self.roster_visible=False;self.live();self.draw()
        elif self.back():pass
        else:self.live();self.draw()
    @locked
    def navigate(self,sequence):
        if self.view=='Settings':
            if not self.menu_saving:
                step=-1 if sequence in (b'\x1b[A',b'\x1b[Z') else 1
                self.menu_selection=(self.menu_selection+step)%7;self.draw()
            return
        if self.view in self.menus and sequence in (b'\x1b[D',b'\x1b[C'):
            m=self.menus[self.view];page=max(1,min(m.get('pages',1),m.get('page',1)+(-1 if sequence==b'\x1b[D' else 1)))
            self.send((m.get('page_command') or {'Rooms':'/rooms ','Room':'/ops ','Help':'/help ','LinkStatus':'/linkstatus '}.get(self.view,'/help '))+str(page));return
        if self.view in {'PMs','PMNew'} and sequence in (b'\x1b[D',b'\x1b[C'):
            self.pm_page=max(1,min(self.pm_pages,self.pm_page+(-1 if sequence==b'\x1b[D' else 1)))
            if self.view=='PMNew':self.send('/pmfind '+self.pm_query+' --page '+str(self.pm_page))
            self.draw();return
        if self.roster_visible:
            if sequence in (b'\x1b[6~',b'\x1b[C') and self.roster_page<self.roster_pages:self.send('/here '+str(self.roster_page+1))
            elif sequence in (b'\x1b[5~',b'\x1b[D') and self.roster_page>1:self.send('/here '+str(self.roster_page-1))
            return
        if sequence in (b'\x1b[6~',b'\x1b[F',b'\x1b[4~'):self.live();self.draw()
    def palette(self):return palette(self.layout)
    def frame(self):
        parts=[b'\x1b[0m\x1b[?7l']
        for y in range(1,self.rows+1):parts.append(self.row(y,RESET))
        def put(y,x,value):parts.append(f'\x1b[{y};{x}H'.encode()+value+RESET)
        return parts,put
    def box(self,put,top,left,bottom,right,color):
        tl,h,tr,v,bl,_,br=self.glyphs()
        put(top,left,color+self.enc(tl+h*(right-left-1)+tr));put(bottom,left,color+self.enc(bl+h*(right-left-1)+br))
        for y in range(top+1,bottom):put(y,left,color+self.enc(v));put(y,right,color+self.enc(v))
    def paint_settings(self):
        p=self.palette();parts,put=self.frame();self.box(put,4,4,21,76,p['border'])
        self.paint_title(put,p)
        put(2,4,p['accent']+b'CALLER SETTINGS / Nothing changes until Save & Return.')
        put(5,7,p['accent']+b'LAYOUT');put(6,7,BODY+('Saved: '+self.layout.replace('-',' ').title()).encode())
        labels=['1  Switchboard     Cobalt / ice blue','2  Corner Booth    Teal / warm accents','3  Night Shift     Amber / burgundy','H  Sidebar         '+('Shown' if self.menu_sidebar else 'Hidden'),'S  Save & Return','C  Cancel','R  Reset to Default']
        for i,(y,label) in enumerate(zip((8,9,10,11,16,17,18),labels)):
            selected='>' if i==self.menu_selection else ' '
            radio='[*] ' if i<3 and LAYOUTS[i]==self.menu_stage else '[ ] ' if i<3 else '    '
            style=p['bar'] if i==self.menu_selection else BODY
            put(y,7,style+self.enc((selected+' '+radio+label).ljust(64)))
        preview=palette(self.menu_stage)
        put(13,7,p['accent']+b'COLOR PREVIEW  '+BODY+self.menu_stage.replace('-',' ').title().encode())
        put(14,7,preview['bar']+b' ROOM '+RESET+b' '+preview['clock']+b'21:45 '+preview['handle']+b'Nova '+BODY+b'Good company. '+preview['action']+b'* waves')
        put(15,7,p['accent']+self.enc('Staged: '+self.menu_stage.replace('-',' ').title()+('  (unsaved)' if self.menu_stage!=self.layout else '')))
        room_count=sum(n for v,n in self.unread.items() if v.startswith('#'));pm_count=sum(n for v,n in self.unread.items() if v.startswith('pm:'))+self.unread.get('PMs',0)
        status='Saving to your authenticated account...' if self.menu_saving else self.menu_error or f'Waiting: {room_count} room messages | {pm_count} private messages'
        put(20,7,(p['pm'] if pm_count else BODY)+self.enc(status[:66]))
        if self.menu_input:put(22,7,BODY+self.enc('Command: '+self.menu_input))
        put(self.rows-2,3,p['accent']+b'Up/Down, Tab: select  Enter: choose  1-3: layout  S: save  C: cancel')
        put(self.rows-1,3,BODY+b'H: sidebar  R: reset for next save  Esc: cancel')
        put(self.rows,3,p['border']+self.enc(('Return to '+self.menu_return+' with its draft')[:75]))
        self.output(b''.join(parts))
    def paint_roster(self):
        p=self.palette();parts,put=self.frame();self.box(put,3,2,22,79,p['border'])
        put(1,1,p['bar']+self.enc((' ETERNAL LINK / ROOM ROSTER / '+self.room).ljust(80)))
        rows=[]
        for line in self.roster_lines:rows+=textwrap.wrap(line.decode('ascii'),73,replace_whitespace=False,drop_whitespace=False) or ['']
        for i,line in enumerate(rows[:17]):put(4+i,4,(p['handle'] if '(' in line else BODY)+self.enc(line[:73]))
        put(self.rows-1,2,p['accent']+b'Enter: refresh  Left/Right or PgUp/PgDn: page  Esc/Tab: back to chat')
        put(self.rows,2,BODY+b'Temporary view. The room transcript is unchanged.')
        self.output(b''.join(parts))
    def paint_chat(self):
        if self.view=='Settings':return self.paint_settings()
        if self.roster_visible:return self.paint_roster()
        if self.windowed and self.sidebar and self.view.startswith('#'):return self.legacy_windows()
        p=self.palette();parts,put=self.frame();amber=self.layout=='night-shift'
        width=(55 if self.layout=='switchboard' else 58) if self.sidebar else 80;side=width+2;end=self.rows-(5 if amber and self.sidebar else 3)
        self.paint_title(put,p)
        if self.paint_navigation(put,p):
            self.footer(put,self.hint());
            if self.view in {'Help','LinkStatus','Roster','Profile'}:
                if self.panel_command:put(self.rows,1,BODY+self.enc(('Shortcut: '+self.panel_command)[:79]))
                self.output(b''.join(parts));return
            prefix=self.prompt();put(self.rows,1,p['pm']+self.enc(prefix[:60])+BODY+bytes(self.typed)[-max(1,79-min(len(prefix),60)):]);parts.append(f'\x1b[{self.rows};{min(80,len(prefix)+len(self.typed)+1)}H'.encode());self.output(b''.join(parts));return
        meta=self.meta.get(self.room,{})
        self.paint_header(put,p,meta)
        put(3,1,p['pm']+self.enc(self.nav_error[:width]) if self.nav_error else p['border']+b'UTC   CALLER    MESSAGE')
        lines=self.transcript(width)
        if self.view=='PMs':lines=[p['pm']+b'PRIVATE MESSAGES - session only',BODY+b'Type a conversation number.',b'']+[BODY+self.enc(f'{n} {d["name"]} +{self.unread.get("pm:"+key,0)}') for n,(key,d) in enumerate(self.conversations.items(),1)]+self.transcript(width,'PMs')
        for i,line in enumerate(lines[-(end-3):]):put(4+i,1,line)
        if self.sidebar:
            self.box(put,3,side,end,79,p['border'])
            inner=78-side
            put(4,side+1,p['bar']+self.enc((' IN ROOM '+str(meta.get('count',len(meta.get('members',[]))))).ljust(inner)[:inner]))
            self.paint_nicks(put,p,meta,side,inner)
            memo=meta.get('memo','')
            if amber:
                put(self.rows-4,1,p['bar']+b' PINNED MEMO'.ljust(80))
                for i,line in enumerate(textwrap.wrap(memo,78)[:2]):put(self.rows-3+i,2,BODY+self.enc(line))
            else:
                put(15,side+1,p['bar']+b' PINNED MEMO'.ljust(inner)[:inner])
                for i,line in enumerate(textwrap.wrap(memo,inner)[:max(0,end-17)]):put(17+i,side+1,BODY+self.enc(line))
        self.footer(put,self.hint())
        prefix=self.prompt()
        put(self.rows,1,p['accent']+self.enc(prefix)+BODY+bytes(self.typed)[-max(1,79-len(prefix)):])
        parts.append(f'\x1b[{self.rows};{min(80,len(prefix)+len(self.typed)+1)}H'.encode())
        self.output(b''.join(parts))

    def paint_header(self,put,p,meta):
        alerts=sum(self.unread.get('pm:'+k,0) for k in self.conversations)+self.unread.get('PMs',0)
        rooms=sum(self.unread.get(v,0) for v in self.joined if v!=self.view)
        new=self.unread.get(self.view,0) if self.review_source is not None else 0
        suffix=((' | New +'+str(new)) if new else '')+((' | Rooms +'+str(rooms)) if rooms else '')+((' | PMs +'+str(alerts)) if alerts else '')
        header='['+self.room+']: '+(meta.get('topic') or 'No topic set')
        limit=79-len(suffix);header=header if len(header)<=limit else header[:limit-3]+'...'
        put(2,1,p['accent']+self.enc(header)+p['pm']+self.enc(suffix))

    def footer(self,put,text):
        style=b'\x1b[0;44;1;37m' if self.layout=='switchboard' else b'\x1b[0;41;1;37m' if self.layout=='corner-booth' else b'\x1b[0;41;1;33m'
        put(self.rows-1,1,style+self.enc(text[:80].ljust(80)))

    def paint_nicks(self,put,p,meta,side,inner):
        members = meta.get('members', [])
        count = meta.get('count', len(members))
        labels = [member['name'].rsplit('@', 1)[0] for member in members]
        aliases = [label.lower() for label in labels]
        first_row = 6
        limit = 7 if count > 8 else 8
        for i, member in enumerate(members[:limit]):
            marker = '~' if member.get('ghost') or member.get('away') else member.get('role', '') or ''
            label = labels[i]
            if aliases.count(label.lower()) > 1:
                _, _, board = member['name'].rpartition('@')
                board = board.removeprefix('eternal-') or board
                label = label[:max(1, inner - len(marker) - len(board[:11]) - 1)] + '@' + board[:11]
            label = marker + label
            if len(label) > inner:
                label = label[:inner - 1] + '~'
            put(first_row + i, side + 1, (p['clock'] if member.get('ghost') else p['handle']) + self.enc(label))
        if count > min(len(members), limit):
            put(13, side + 1, p['accent'] + self.enc(f'+{count - min(len(members), limit)} more'))
    
    def paint_title(self,put,p):
        status=('STATUS: '+self.status) if self.status else ''
        middle=('[AFK] ' if self.away else '')+status
        if len(middle)>41:middle=middle[:38]+'...'
        if len(middle)>38:middle=middle[:35]+'...'
        put(1,1,p['bar']+self.enc(' ETERNAL LINK | '+middle.ljust(38)+'  '+self.layout.upper().replace('-',' ').rjust(24)))
