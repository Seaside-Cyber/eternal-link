"""Caller navigation. All lookup, room access and authority decisions stay on hub."""
from collections import deque
import re
from terminal_menu import BODY, RESET

class NavigationMixin:
    def init_navigation(self):
        self.last_public='#lobby';self.last_pm='PMs';self.overlay_return=None;self.overlay_source=None;self.overlay_review=None;self.overlay_page=None;self.public_anchors={};self.panel_command='';self.profile_return=None;self.profile_source=None;self.readonly_enter_until=0;self.sidebar_anchor=None
        self.pm_return='#lobby';self.pm_query='';self.pm_pending=None;self.pm_choices=[];self.pm_page=1;self.pm_pages=1
        self.pending_out={};self.room_refresh_pending=False;self.pm_deferred=None;self.nav_error='';self.menus={};self.create_values=[]

    def back(self,direct=False):
        if self.view in {'Help','LinkStatus'} and self.overlay_return:
            target=self.overlay_return
            source=self.overlay_source;page=self.overlay_page;unread=self.unread.get(target,0)
            if target.startswith('#') and target not in self.joined:target=self.room;source=list(self.source(target));unread=0
            self.overlay_return=None;self.switch_view(target)
            if target.startswith(('#','pm:')):self.review_view=target;self.review_source=source;self.unread[target]=unread
            if target=='PMs':self.pm_page=page or 1
            self.draw();return True
        if self.view=='Profile' and self.menus.get('Profile',{}).get('profile',{}).get('preview'):self.send('/profile edit');return True
        if self.view=='ProfileEdit':self.send('/profile cancel');return True
        if self.view in {'Profile','ProfileChoose'} and self.profile_return:
            self.back_profile();return True
        if self.view=='Roster' or self.view=='Profile':
            target=self.last_public if self.last_public in self.joined else self.room;anchor=self.public_anchors.get(target);count=self.unread.get(target,0);self.switch_view(target)
            if anchor is not None:self.review_view=target;self.review_source=anchor;self.unread[target]=count
            self.draw();return True
        if self.view.startswith('pm:') and not direct:self.switch_view('PMs')
        elif self.view in {'PMs','PMNew'} or self.view.startswith('pm:'):
            self.switch_view(self.pm_return if self.pm_return in self.joined else self.room)
        elif self.view in {'Rooms','Room','RoomCreate','Help','LinkStatus'}:self.switch_view(self.room)
        else:return False
        return True

    def back_profile(self):
        target=self.profile_return or self.last_public;self.profile_return=None
        source=self.profile_source;self.profile_source=None;count=self.unread.get(target,0)
        self.switch_view(target if not target.startswith('#') or target in self.joined else self.room)
        if source is not None and target==self.view and target.startswith(('#','pm:')):self.review_view=target;self.review_source=source;self.unread[target]=count
        self.draw()

    def begin_pm(self,query,message=None):
        self.pm_query=query;self.pm_pending=message;self.nav_error='Looking up '+query+'...'
        self.switch_view('PMNew');self.send('/pmopen '+query)

    def nav_command(self,text):
        if text=='/back' and (self.view in {'PMs','PMNew','Rooms','Room','RoomCreate','Help','LinkStatus'} or self.view.startswith('pm:')):self.back(True);return True
        if text in {'/height 24','/height 25'}:
            self.rows = min(int(text[-2:]), self.available_rows)
            self.draw()
            return True
        if text.startswith('/pm '):
            query,_,message=text[4:].partition(' ')
            if re.fullmatch('[a-z0-9-]{1,20}/[a-z0-9_-]{1,24}',query):
                self.conversations.setdefault(query,dict(name=query,lines=deque(maxlen=80)));self.switch_view('pm:'+query)
                if message:self.pending_out[query]=message.encode();return False
                self.pm_query=query;self.send('/pmopen '+query);return True
            self.begin_pm(query,message or None);return True
        if self.view=='PMNew' and not text.startswith('/'):
            if text.isdigit() and 1<=int(text)<=len(self.pm_choices):self.begin_pm(self.pm_choices[int(text)-1]['id'],self.pm_pending)
            elif text:self.begin_pm(text,self.pm_pending)
            return True
        if self.view=='RoomCreate' and not text.startswith('/'):
            value=text.strip()
            if not self.create_values and value.lower()=='private':value='invite'
            valid=value in {'public','invite'} if not self.create_values else bool(re.fullmatch('[a-z0-9-]{1,24}',value)) if len(self.create_values)==1 else True
            if not valid:self.nav_error='Choose public or private.' if not self.create_values else 'Name: 1-24 letters, numbers or hyphens.';self.draw();return True
            if len(self.create_values)>=2:value=value[:96]
            self.create_values.append(value.replace('|','/'));self.nav_error=''
            if len(self.create_values)==4:
                access,name,topic,memo=self.create_values;self.send('/create '+access+' '+name+' | '+topic+' | '+memo);self.nav_error='Creating room...'
            self.draw();return True
        if self.view=='PMs' and not text.startswith('/'):
            if text.lower() in {'n','new'}:self.open_new_pm()
            elif text.lower() in {'b','back','0'}:self.back(True)
            else:
                keys=list(self.conversations)
                if text.isdigit() and 1<=int(text)<=len(keys):self.switch_view('pm:'+keys[int(text)-1])
            return True
        if self.view in self.menus and not text.startswith('/'):
            self.menu_choice(text);return True
        return False

    def open_new_pm(self):
        self.pm_query='';self.pm_pending=None;self.pm_choices=[];self.nav_error='';self.switch_view('PMNew');self.send('/pmfind')

    def menu_choice(self,key):
        if key.lower() in {'b','back','0'} and self.view!='Room':self.back(True);return
        menu=self.menus.get(self.view,{})
        if self.view=='Room' and self.meta.get(self.room,{}).get('operator') is False:
            self.nav_error='Only a room operator may change room controls.';self.draw();return
        choice=next((c for c in menu.get('choices',[]) if c['key'].casefold()==key.casefold()),None)
        if self.view=='Room' and key.lower()=='x' and 'you_owner' in self.meta.get(self.room,{}):
            if not self.meta[self.room]['you_owner']:self.nav_error='Only the current owner may transfer ownership.';self.draw();return
            choice=dict(command='/owner ',edit=True)
        if not choice:return
        cmd=choice['command'];self.nav_error=''
        if self.view=='Room' and key.lower()=='m':cmd='/mode -m' if self.meta.get(self.room,{}).get('moderated') else '/mode +m'
        if cmd=='@create':self.create_values=[];self.switch_view('RoomCreate')
        elif choice.get('edit'):self.typed[:]=cmd.encode();self.draw()
        else:self.send(cmd)

    def nav_key(self,char):
        if self.view in {'Help','LinkStatus','Roster','Profile'}:
            if char in (10,13):
                import time;self.readonly_enter_until=time.monotonic()+.25
                command=self.panel_command;self.panel_command=''
                if command:
                    if command=='/back':self.back(True)
                    elif re.fullmatch(r'/help [1-7]|/linkstatus(?: [1-9][0-9]*)?|/profile [a-z0-9-]+/[a-z0-9_-]+(?: --page [1-9][0-9]*)?|/here(?: (?:all|room))?(?: [1-9][0-9]*)?',command):self.send(command)
                else:self.back(True)
                return True
            if self.panel_command or char==47:
                if char in (8,127):self.panel_command=self.panel_command[:-1]
                elif 32<=char<=126 and len(self.panel_command)<100:self.panel_command+=chr(char)
                self.draw();return True
            if char in range(32,127):
                if chr(char).lower()=='b':
                    self.back(True);import time;self.swallow_enter=True;self.exit_guard=time.monotonic()+.2
                else:self.menu_choice(chr(char))
                return True
        if char==2 and self.view.startswith('pm:'):self.back();return True
        if self.typed or char not in range(32,127):return False
        key=chr(char)
        if self.view=='PMs' and key.lower() in {'n','b','0'}:
            if key.lower()=='n':self.open_new_pm()
            else:self.back(True)
        elif self.view in self.menus and self.view!='Room' and key.lower()=='b':self.back(True)
        elif self.view=='Room' and key.lower()=='x' and self.meta.get(self.room,{}).get('you_owner'):self.menu_choice(key)
        elif self.view in self.menus and any(c['key'].casefold()==key.casefold() for c in self.menus[self.view].get('choices',[])):
            self.menu_choice(key)
        else:return False
        # A following CR belongs to this menu key, never the restored draft.
        import time
        if self.view.startswith(('#','pm:')):self.swallow_enter=True;self.exit_guard=time.monotonic()+.2
        return True

    def nav_event(self,event):
        kind=event['type']
        if kind=='profile_done':
            import time;self.readonly_enter_until=time.monotonic()+.25
            self.typed.clear();self.back_profile();return True
        if kind=='menu':
            refresh=event['view']=='Room' and self.room_refresh_pending
            if event['view']=='Room':self.room_refresh_pending=False
            self.menus[event['view']]=event
            if refresh and self.view!='Room':return True
            target=event['view']
            if target in {'Help','LinkStatus'} and self.view not in {'Help','LinkStatus'}:
                self.overlay_return=self.last_public if self.last_public in self.joined else self.room;self.overlay_source=list(self.source(self.overlay_return)) if self.view==self.overlay_return else list(self.public_anchors.get(self.overlay_return,self.source(self.overlay_return)));self.overlay_page=1
            if target in {'Profile','ProfileEdit','ProfileChoose'} and self.view not in {'Profile','ProfileEdit','ProfileChoose'}:
                self.profile_return=self.view;self.profile_source=list(self.source(self.view))
            self.panel_command='';self.nav_error=''
            if self.view!=target:self.switch_view(target)
            else:self.draw()
            return True
        if kind=='pm_candidates':
            self.pm_choices=event['matches'];self.pm_page=event['page'];self.pm_pages=event['pages'];self.draw();return True
        if kind=='pm_open':
            if event.get('query')!=self.pm_query:return True
            if self.view!='PMNew' and event.get('query')==event.get('peer') and event['peer'] in self.conversations:
                self.conversations[event['peer']]['name']=event['name'];self.pm_query='';self.draw();return True
            if self.view=='Settings' and self.menu_return=='PMNew':self.pm_deferred=event;return True
            if self.view!='PMNew':return True
            key=event['peer'];self.conversations.setdefault(key,dict(name=event['name'],lines=deque(maxlen=80)))['name']=event['name']
            content=self.pm_pending;self.pm_query='';self.pm_pending=None;self.nav_error=''
            if content:self.drafts['pm:'+key]=content.encode()
            self.switch_view('pm:'+key)
            if content:
                self.pending_out[key]=content.encode();self.typed.clear();self.send('/pm '+key+' '+content)
            return True
        if kind=='pm_error':
            self.nav_error=event['error'];query=event['query']
            if self.view=='PMNew':self.send('/pmfind '+query)
            if query in self.pending_out:
                content=self.pending_out.pop(query);self.drafts['pm:'+query]=content
                if self.view=='pm:'+query:self.typed[:]=content
            self.draw();return True
        return False

    def hint(self):
        if self.view.startswith('pm:'):return 'Tab or /back: '+self.pm_return+' | Esc: PM list | /pms /help'
        if self.view in {'PMs','PMNew'}:return 'Tab/Esc or /back: '+self.pm_return+' | N: New message | /help'
        if self.view in {'Help','LinkStatus'}:
            menu=self.menus[self.view];return 'Enter  Back to chat | '+('R: Refresh | ' if self.view=='LinkStatus' else '')+'Left/Right Pages | '+('1-7 Jump | ' if self.view=='Help' else '')+'Esc/B Back'
        if self.view=='Roster':return 'Enter Chat | 1-3 Profile | A All online | O Room | Left/Right Pages'
        if self.view=='Profile' and self.menus[self.view].get('profile',{}).get('preview'):return 'Enter  Back to editor | E Edit | Preview only; S saves in editor'
        if self.view=='Profile':return 'Enter  Back to chat | '+('E Edit profile | ' if self.menus[self.view].get('profile',{}).get('own') else '')+'Esc/B Back'
        if self.view=='ProfileEdit':return '1-6 Edit | - Clear | P Preview | S Save | C/Esc Cancel'
        if self.view in self.menus:
            menu=self.menus[self.view];return 'Esc or /back: '+self.room+' | Left/Right: page '+str(menu.get('page',1))+'/'+str(menu.get('pages',1))+' | /help'
        if self.view=='RoomCreate':return 'Esc: return to '+self.room+' | Enter: next field | /back: cancel'
        if self.review_source is not None:return 'PgDn Live | '+('/sidebar' if self.sidebar else '/sidebar Show roster + memo')+' | Tab PMs | Enter Roster | /fun /help'
        return 'Tab PMs | Enter Roster | /rooms | /sidebar | /fun | /settings | /help' if self.sidebar else '/sidebar Show roster + memo | Tab PMs | Enter Roster | /fun /help'

    def prompt(self):
        if self.view in {'Help','LinkStatus','Roster','Profile'}:return ''
        if self.view.startswith('pm:'):return 'To '+self.conversations.get(self.view[3:],{}).get('name',self.view[3:])+' > '
        if self.view=='PMNew':return 'Find caller > '
        if self.view=='RoomCreate':return ['Public or private','Room name','Topic (- for none)','Pinned memo (- for none)'][min(3,len(self.create_values))]+' > '
        return self.view+' > '

    def paint_navigation(self,put,p):
        """Full-width PM/menu panes, leaving the last two rows exclusively for input."""
        if self.view not in {'PMs','PMNew','RoomCreate'} and not self.view.startswith('pm:') and self.view not in self.menus:return False
        if self.view=='Profile' and self.menus[self.view].get('profile'):return self.paint_profile(put,p)
        if self.view=='Help':return self.paint_help(put,p)
        if self.view=='LinkStatus' and self.menus[self.view].get('dashboard'):return self.paint_dashboard(put,p)
        private=self.view.startswith('pm:') or self.view in {'PMs','PMNew'}
        put(2,1,(p['pm'] if private else p['accent'])+self.enc('PRIVATE / SESSION ONLY' if self.view.startswith('pm:') or self.view in {'PMs','PMNew'} else self.menus.get(self.view,{}).get('title','CREATE A ROOM')))
        back_label='[Back to PM list: Esc or Ctrl+B]' if self.view.startswith('pm:') else '[Esc: Back to '+(self.pm_return if self.view=='PMNew' else self.room)+']' if self.view in {'Room','RoomCreate','PMNew'} else '[B: Back to '+(self.pm_return if self.view in {'PMs','PMNew'} else self.room)+']'
        if self.view in {'Help','LinkStatus'}:back_label='[B / Esc - Back to chat]  Page '+str(self.menus[self.view].get('page',1))+'/'+str(self.menus[self.view].get('pages',1))
        put(3,1,p['accent']+self.enc(back_label))
        if self.view=='PMs':
            lines=['N - New message','Choose a conversation number (page with Left/Right).','']
            keys=list(self.conversations);page=self.pm_page;self.pm_pages=max(1,(len(keys)+9)//10);self.pm_page=min(page,self.pm_pages)
            for i,key in enumerate(keys[(self.pm_page-1)*10:self.pm_page*10],(self.pm_page-1)*10+1):lines.append(f'{i:2} {self.conversations[key]["name"]}  unread {self.unread.get("pm:"+key,0)}')
            lines+=['No conversations yet. Press N to find someone.'] if not keys else []
            for i,line in enumerate(lines[:15]):put(6+i,2,BODY+self.enc(line[:77]))
            for i,line in enumerate(self.transcript(77,'PMs')[-4:]):put(18+i,2,line)
        elif self.view=='PMNew':
            put(6,2,BODY+b'Enter a handle or board/account ID. Collisions need a board choice.')
            for i,c in enumerate(self.pm_choices[:6],1):put(8+i,2,p['handle']+self.enc(f'{i} {c["name"]} ({c["id"]})'[:77]))
            put(17,2,BODY+b'Choose a number or type Amy@board. /pmfind QUERY --page N')
            if self.pm_pending:put(19,2,p['pm']+b'Private draft retained; it will never be sent to a room.')
        elif self.view=='RoomCreate':
            lines=['Create a persistent public or invite-only room.', 'Owner, operators, bans and invitations survive hub restart.', 'Invite-only names and contents are hidden from nonmembers.', '', 'Enter public or private. Use - for an empty topic or memo.']
            lines += [label+': '+value for label,value in zip(('Visibility','Name','Topic','Memo'),self.create_values)]
            for i,line in enumerate(lines):put(6+i,2,BODY+self.enc(line[:77]))
        elif self.view.startswith('pm:'):
            lines=self.transcript(78)
            for i,line in enumerate(lines[-(self.rows-8):]):put(6+i,1,line)
        else:
            menu=self.menus[self.view]
            lines=list(menu.get('lines',[]));meta=self.meta.get(self.room,{})
            if self.view=='Room' and meta.get('operator') and not menu.get('choices') and not self.room_refresh_pending:
                self.room_refresh_pending=True;self.send('/room')
            if self.view=='Room' and 'owner' in meta and len(lines)>=3:
                lines[1]='Owner: '+(meta['owner'] or 'Network administration')
                if menu.get('page',1)==1:
                    stop=3
                    while stop<len(lines) and lines[stop].startswith('  '):stop+=1
                    lines=lines[:3]+(['  '+who for who in meta.get('operators',[])] or ['  Owner only; none assigned.'])+lines[stop:]
                lines=[line for line in lines if not line.startswith('X Transfer owner')]
                if meta.get('you_owner'):lines.insert(max(0,len(lines)-1),'X Transfer owner (owner only)')
                if meta.get('operator') is False:
                    stop=3
                    while stop<len(lines) and lines[stop].startswith('  '):stop+=1
                    lines=lines[:stop]+['Member: ask a room operator for changes.','Safety: /ignore HANDLE | /report ID REASON']
            for i,line in enumerate(lines[:15]):
                if self.view=='Room' and i==0 and 'moderated' in self.meta.get(self.room,{}):line=line.split(' | +m')[0].split(' | -m')[0]+(' | +m (voice required)' if self.meta[self.room]['moderated'] else ' | -m (open chat)')
                # Section/command colors are applied after clipping trusted hub text.
                put(5+i,2,(p['accent'] if line.startswith(('/', 'Owner:', 'T Topic', 'V Voice', 'X Transfer')) else BODY)+self.enc(line[:77]))
        if self.nav_error:put(self.rows-2,1,p['pm']+self.enc(self.nav_error[:79]))
        return True

    def section(self,put,p,row,label):
        put(row,1,p['bar']+self.enc((' '+label)[:80].ljust(80)))

    def paint_help(self,put,p):
        menu=self.menus['Help'];self.section(put,p,2,menu.get('title','HELP')+'  ['+str(menu.get('page',1))+'/'+str(menu.get('pages',1))+']')
        put(3,2,p['accent']+b'1 Quick Start  2 Rooms  3 PMs  4 Actions  5 Appearance  6 Sysop  7 Games')
        for i,line in enumerate(menu.get('lines',[])[:15]):
            parts=re.split(r' {2,}',line,maxsplit=1)
            if len(parts)==2:put(5+i,2,p['accent']+self.enc(parts[0])+BODY+self.enc((' '*(max(1,12-len(parts[0])))+parts[1])[:77-len(parts[0])]))
            else:put(5+i,2,(p['accent'] if line.startswith('/') else BODY)+self.enc(line[:77]))
        if self.nav_error:put(self.rows-2,1,p['pm']+self.enc(self.nav_error[:79]))
        return True

    def paint_dashboard(self,put,p):
        menu=self.menus['LinkStatus'];d=menu['dashboard'];page=str(menu.get('page',1))+'/'+str(menu.get('pages',1))
        self.section(put,p,2,'SYSOP DASHBOARD / '+page)
        for x,width,label,key in ((1,26,'BOARDS WITH CALLER LINKS','linked'),(28,26,'NETWORK CALLER SESSIONS','active'),(55,26,'YOUR BOARD SESSIONS','own')):
            put(3,x,p['bar']+self.enc(label[:width].ljust(width)))
            put(4,x,p['accent']+self.enc(str(d[key]).ljust(width)))
        put(5,2,p['accent']+self.enc(('CLIENT VERSION: '+d.get('client','Unknown'))[:77]))
        put(21,2,BODY+self.enc(f'Ghost sessions: {d["ghosts"]} network / {d["own_ghosts"]} your board'))
        self.section(put,p,6,'HUB');put(7,2,BODY+self.enc(('Uptime '+d['uptime']+' | IRC relay: '+d['relay'])[:77]))
        self.section(put,p,8,'BOARDS / '+page)
        put(9,2,p['accent']+self.enc(f'{"Board":<22} {"Platform":<13} {"Link":<9}{"Active":>5} {"Ghosts":>6}'))
        for i,board in enumerate(d['boards'][:3]):
            row=10+2*i
            put(row,2,BODY+self.enc(f'{board["name"][:21]:<22} {board["platform"][:12]:<13} ')+(p['action'] if board['active'] else p['clock'])+self.enc(f'{board["state"]:<9}')+BODY+self.enc(f'{board["active"]:>5} {board["ghosts"]:>6}'))
            put(row+1,3,p['clock']+self.enc(('Last caller entry UTC: '+board['last_entry'])[:76]))
        put(16,2,p['clock']+b'No board heartbeat: zero callers = Unknown. Active = caller sessions.')
        self.section(put,p,17,'ACTIVITY / '+d['window']+' / '+d['scope'])
        put(18,2,p['accent']+b'Entries '+BODY+self.enc(str(d['entries']))+p['accent']+b'  |  Unique callers '+BODY+self.enc(str(d['unique'])))
        put(19,2,p['accent']+b'Room messages '+BODY+self.enc(str(d['messages']))+p['accent']+b'  |  Actions '+BODY+self.enc(str(d['actions'])))
        put(20,2,p['clock']+b'UTC calendar day. Entries include reconnects; PMs are excluded.')
        if self.nav_error:put(self.rows-2,1,p['pm']+self.enc(self.nav_error[:79]))
        return True

    def paint_profile(self,put,p):
        import textwrap
        card=self.menus['Profile']['profile'];name=card['name'].split('@')[0]
        self.section(put,p,2,'PROFILE / '+name+' / '+card['board'])
        self.section(put,p,4,'STATUS (public)'+(' [AFK]' if card['away'] else ''))
        put(5,2,p['accent']+self.enc((card['status'] or 'Not set')[:76]))
        self.section(put,p,6,'BIO (public)')
        for i,line in enumerate(textwrap.wrap(card['bio'] or 'No bio yet.',76)[:4]):put(7+i,2,BODY+self.enc(line))
        if card.get('away') and card.get('away_note'):put(11,2,p['clock']+self.enc(('AFK note (public): '+card['away_note'])[:76]))
        row=12
        for label,key in (('City','city'),('State/Province','region'),('Country','country'),('Website or social link','url')):
            if card.get(key):
                for line in textwrap.wrap(label+': '+card[key],76)[:3]:put(row,2,BODY+self.enc(line));row+=1
        if card.get('legacy_location') and not any(card.get(k) for k in ('city','region','country')):
            put(row,2,BODY+self.enc(('Previous location: '+card['legacy_location'])[:76]));row+=1
        if row<=20:put(row,2,p['clock']+self.enc(('Current session: '+card['session']+' | Cumulative: unavailable')[:76]));row+=1
        if row<=21:put(row,2,p['accent']+self.enc(('Verified: '+card['roles'])[:76]))
        if card.get('own') and card.get('choose_link'):put(22,2,p['accent']+b'E Edit: choose which previous website/social link to display.')
        if self.nav_error:put(self.rows-2,1,p['pm']+self.enc(self.nav_error[:79]))
        return True
