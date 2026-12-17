"""Persistent, identity-scoped rooms and bounded terminal menus owned by the hub."""
import re
from gathering import GatheringMixin

BUILTINS=('lobby','retro','ansi','doors','majormud','help','off-topic','irc')

class RoomsMixin(GatheringMixin):
    def init_rooms(self):
        self.init_gathering()
        self.stats.executescript('''
          CREATE TABLE IF NOT EXISTS room_policy(room TEXT PRIMARY KEY, owner TEXT NOT NULL DEFAULT '',
            access TEXT NOT NULL DEFAULT 'public', moderated INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS room_acl(room TEXT, caller TEXT, invited INTEGER DEFAULT 0,
            operator INTEGER DEFAULT 0, voiced INTEGER DEFAULT 0, banned INTEGER DEFAULT 0,
            PRIMARY KEY(room,caller));
          CREATE TABLE IF NOT EXISTS caller_ignore(caller TEXT, target TEXT, PRIMARY KEY(caller,target));
          CREATE TABLE IF NOT EXISTS harassment_report(seq INTEGER PRIMARY KEY, caller TEXT, target TEXT,
            reason TEXT, created INTEGER DEFAULT (unixepoch()));
        ''')
        for room,owner,access,moderated in self.stats.execute('SELECT * FROM room_policy'):
            if access=='invite':
                members={r[0] for r in self.stats.execute('SELECT caller FROM room_acl WHERE room=? AND invited=1 AND banned=0',(room,))}
                self.private[room]=(owner,members|{owner})
            if moderated:self.community.quiet.add(room)
        for room,caller in self.stats.execute('SELECT room,caller FROM room_acl WHERE voiced=1 AND banned=0'):
            self.community.voice.setdefault(room,set()).add(caller)

    @property
    def public(self):
        builtins = tuple(room for room in BUILTINS if room not in self.private)
        saved = tuple(row[0] for row in self.stats.execute(
            "SELECT room FROM room_policy WHERE owner<>'' AND access='public' ORDER BY room")
                      if row[0] not in builtins)
        return builtins + saved

    def banned(self,caller,room):
        return self.stats.execute('SELECT 1 FROM room_acl WHERE room=? AND caller=? AND banned=1',(room,caller.id)).fetchone() is not None

    def acl(self,room,account,field,value):
        assert field in {'invited','operator','voiced','banned'}
        with self.stats:
            self.stats.execute('INSERT OR IGNORE INTO room_acl(room,caller) VALUES(?,?)',(room,account))
            self.stats.execute('UPDATE room_acl SET '+field+'=? WHERE room=? AND caller=?',(value,room,account))

    def ignored(self,viewer,sender):
        return self.stats.execute('SELECT 1 FROM caller_ignore WHERE caller=? AND target=?',(viewer,sender)).fetchone() is not None

    def resolve_online(self,caller,query,room=None):
        query=query.casefold().strip()
        peers=[p for p in self.online.values() if (room is None or room in p.rooms) and
               (p.id==query or p.name.casefold()==query or p.name[:-(len(p.id.split('/')[0])+1)].casefold()==query)]
        if len(peers)==1:return peers[0],None
        if not peers:return None,'Caller unavailable'+(' in this room; they may have left.' if room else ' or offline. Use /pmfind HANDLE.')
        return None,'Ambiguous handle. Choose: '+', '.join(p.name+' ('+p.id+')' for p in sorted(peers,key=lambda p:p.id)[:4])

    def menu(self,caller,view,title,lines,choices=(),page=1,pages=1,**data):
        if caller.menus:self.ui_send(caller,type='menu',view=view,title=title,lines=lines[:15],choices=list(choices),page=page,pages=pages,**data)
        if not caller.menus:
            caller.send(title+f' | page {page}/{pages}')
            for line in lines[:15]:caller.send(line)
            for c in choices:caller.send(c['key']+' '+c['label']+' | '+('/create public|invite NAME | TOPIC | MEMO' if c['command']=='@create' else c['command']))

    def rooms_menu(self,caller,arg):
        page=int(arg) if arg.isdigit() else 1
        visible=list(self.public)+(['staff'] if self.community.operator(caller,{}) else [])+[r for r,(_,m) in self.private.items() if caller.id in m and not self.banned(caller,r)]
        visible=[r for r in visible if self.room_access(caller,r)]
        pages=max(1,(len(visible)+5)//6);page=min(max(1,page),pages)
        lines=['Public rooms and your invited rooms. Choose a number to join.'];choices=[]
        for i,name in enumerate(visible[(page-1)*6:page*6],1):
            count=sum(name in p.rooms for p in self.online.values())
            lines.append(f'{i}  #{name}  ({count} here)'+(' [invite-only]' if name in self.private else '')+(' +m' if name in self.community.quiet else ''))
            choices.append(dict(key=str(i),label='#'+name,command='/join '+name))
        if not getattr(caller, "web_guest", False):
            lines += ['', 'N New room (public or private)   O Current room controls',
                      'Invitees can select an invited room here or use /join #NAME.']
        lines.append('Sysops: /gathering #ROOM board BOARD | /defaultroom #ROOM') if self.gathering_admin(caller) else None
        if not getattr(caller, "web_guest", False):
            choices += [dict(key='N',label='Create a persistent room',command='@create'),dict(key='O',label='Current room controls',command='/room')]
        self.menu(caller,'Rooms','ROOM DIRECTORY',lines,choices,page,pages)

    def create_room(self,caller,arg):
        header,*fields=arg.split('|');parts=header.split()
        if len(parts)!=2 or parts[0] not in {'public','private','invite'}:
            caller.send('Create: /create public|invite NAME | TOPIC | PINNED MEMO');return
        access,name=parts;name=name.lower().lstrip('#')
        if access=='private':access='invite'
        owned=self.stats.execute("SELECT count(*) FROM room_policy WHERE owner=?",(caller.id,)).fetchone()[0]
        if not re.fullmatch('[a-z0-9-]{1,24}',name) or name in (*self.public,'staff') or name in self.private:
            caller.send('Choose an unused room name: 1-24 letters, numbers or hyphens.');return
        if owned>=2 or self.stats.execute("SELECT count(*) FROM room_policy WHERE owner<>''").fetchone()[0]>=64 or len(caller.rooms)>=8:
            caller.send('Room limit reached (2 owned, 64 network, 8 joined).');return
        topic=fields[0].strip()[:160] if fields else '';memo=fields[1].strip()[:160] if len(fields)>1 else ''
        if topic=='-':topic=''
        if memo=='-':memo=''
        with self.stats:
            self.stats.execute('INSERT INTO room_policy VALUES(?,?,?,0)',(name,caller.id,access))
            self.stats.execute('INSERT OR REPLACE INTO room_note VALUES(?,?,?)',(name,topic,memo))
        self.acl(name,caller.id,'invited',1)
        if access=='invite':self.private[name]=(caller.id,{caller.id})
        self.move(caller,name)
        caller.send('Persistent room created. Room authority only; /room for controls.')

    def room_controls(self,caller,page=1):
        room=caller.room
        row=self.stats.execute('SELECT owner,access FROM room_policy WHERE room=?',(room,)).fetchone()
        owner=row[0] if row else self.private.get(room,('Network administration',()))[0]
        operators=[r[0] for r in self.stats.execute('SELECT caller FROM room_acl WHERE room=? AND operator=1 AND banned=0 ORDER BY caller',(room,))]
        pages=max(1,(len(operators)+3)//4);page=min(max(1,page),pages)
        lines=['#'+room+' | '+('Invite-only' if room in self.private else 'Public')+(' | +m (voice required)' if room in self.community.quiet else ' | -m (open chat)'),
               'Owner: '+(owner or 'Network administration'),'Room operators (plus network moderators):']
        lines += ['  '+x for x in operators[(page-1)*4:page*4]] or ['  Owner only; none assigned.']
        assignment=self.stats.execute('SELECT board FROM room_assignment WHERE room=?',(room,)).fetchone()
        if assignment:lines.append('Gathering BBS: '+assignment[0]+' (verified board Sysops manage)')
        choices=[]
        if self.room_operator(caller,room):
            choices=[dict(key=k,label=label,command=cmd,edit=edit) for k,label,cmd,edit in (
                ('T','Topic','/topic ',True),('P','Pinned memo','/memo ',True),('I','Invite caller','/invite ',True),
                ('K','Kick','/kick ',True),('B','Ban','/ban ',True),('U','Unban','/unban ',True),
                ('V','Voice +v / -v','/mode +v ',True),('O','Operator +o / -o','/mode +o ',True),
                ('M','Toggle moderated','/mode -m' if room in self.community.quiet else '/mode +m',False))]
            if owner==caller.id:choices.append(dict(key='X',label='Transfer ownership',command='/owner ',edit=True))
            lines+=['T Topic   P Memo    I Invite   K Kick   B Ban   U Unban',
                    'V Voice   O Operator  M Toggle +m/-m',
                    '/mode +/-v HANDLE | /mode +/-o HANDLE',
                    'X Transfer owner (owner only)' if owner==caller.id else 'Room operators have no network authority.']
        else:lines+=['Member: ask a room operator for changes.','/ops lists operators. /invite requires an operator.']
        lines+=['/notice set TEXT | /notice clear (room operators)', 'Safety: /ignore HANDLE | /report ID REASON']
        if self.gathering_admin(caller):
            lines=lines[:12]+['/gathering #ROOM board BOARD | user BOARD/ID | clear','/defaultroom #ROOM | clear (your BBS; separate setting)']
        self.menu(caller,'Room','ROOM CONTROLS',lines,choices,page,pages)

    def evict(self,peer,room,reason):
        if room not in peer.rooms:return
        peer.rooms.discard(room);peer.send('Room access ended: '+reason)
        if peer.room==room:
            dest=next((r for r in sorted(peer.rooms) if self.room_access(peer,r)),None) or next(r for r in self.public if self.room_access(peer,r))
            self.move(peer,dest)
        else:self.channel_state(peer)
        self.room_info()

    def moderate_room(self,caller,cmd,arg):
        room=caller.room
        if not self.room_operator(caller,room):caller.send('Only a room operator may change room modes or membership.');return
        mode,target=(arg.split(' ',1)+[''])[:2] if cmd=='/mode' else ('',arg)
        if cmd=='/mode' and mode in {'+m','-m'} and not target:
            if mode=='+m':self.community.quiet.add(room)
            else:self.community.quiet.discard(room)
            with self.stats:
                self.stats.execute('INSERT OR IGNORE INTO room_policy(room) VALUES(?)',(room,))
                self.stats.execute('UPDATE room_policy SET moderated=? WHERE room=?',(int(mode=='+m'),room))
            self.room_send(room,f'* {caller.name} set #{room} {mode}.');self.room_info();return
        field={'/voice':'voiced','/devoice':'voiced','/op':'operator','/deop':'operator'}.get(cmd)
        if cmd=='/mode':field={' +v':'voiced',' -v':'voiced',' +o':'operator',' -o':'operator'}.get(' '+mode)
        if cmd=='/unban':
            account=self.community.resolve(caller,target)
            if account:self.acl(room,account,'banned',0);caller.send('Unbanned '+account+'. Invite again if needed.')
            return
        peer,error=self.resolve_online(caller,target,room if cmd in {'/kick','/voice','/devoice','/op','/deop','/owner'} or field else None)
        if error and cmd=='/ban':
            account=self.community.resolve(caller,target)
            if not account:return
            row=self.stats.execute('SELECT owner FROM room_policy WHERE room=?',(room,)).fetchone()
            if (row and row[0]==account) or self.stats.execute('SELECT 1 FROM moderator WHERE id=?',(account,)).fetchone():caller.send('Cannot ban the owner or a network moderator.');return
            self.acl(room,account,'banned',1);self.acl(room,account,'operator',0);self.acl(room,account,'voiced',0);self.acl(room,account,'invited',0)
            self.community.voice.get(room,set()).discard(account)
            if room in self.private:self.private[room][1].discard(account)
            caller.send('Banned '+account+'.');return
        if error:caller.send(error);return
        if cmd=='/invite':
            if getattr(peer, "web_guest", False):
                caller.send("Invite-only rooms require a signed-in BBS account.")
                return
            if self.banned(peer,room):caller.send('Caller is banned. Unban first.');return
            self.acl(room,peer.id,'invited',1)
            if room in self.private:self.private[room][1].add(peer.id)
            peer.send(f'{caller.name} invited you to a private room. Use /join {room}.' if room in self.private else f'{caller.name} invited you to #{room}. Use /join {room}.')
            caller.send('Invited '+peer.name+'.');return
        row=self.stats.execute('SELECT owner FROM room_policy WHERE room=?',(room,)).fetchone()
        owner=row[0] if row else self.private.get(room,('',()))[0]
        if cmd=='/owner':
            if owner!=caller.id:caller.send('Only the current owner may transfer ownership.');return
            with self.stats:self.stats.execute('UPDATE room_policy SET owner=? WHERE room=?',(peer.id,room))
            if room in self.private:self.private[room]=(peer.id,self.private[room][1])
            self.acl(room,caller.id,'operator',1);self.acl(room,peer.id,'invited',1)
            self.room_send(room,f'* {caller.name} transferred ownership to {peer.name}.');self.room_info();return
        if cmd in {'/kick','/ban'}:
            if peer.id==owner or self.community.operator(peer,{}):caller.send('Cannot remove the room owner or a network moderator.');return
            if cmd=='/ban':
                self.acl(room,peer.id,'banned',1);self.acl(room,peer.id,'operator',0);self.acl(room,peer.id,'voiced',0)
                self.community.voice.get(room,set()).discard(peer.id)
            if room in self.private:self.private[room][1].discard(peer.id);self.acl(room,peer.id,'invited',0)
            self.room_send(room,f'* {caller.name} {"banned" if cmd=="/ban" else "kicked"} {peer.name}.')
            self.evict(peer,room,cmd[1:]+' by '+caller.name);return
        if field:
            enabled=cmd in {'/voice','/op'} or mode.startswith('+')
            self.acl(room,peer.id,field,int(enabled))
            if field=='voiced':
                voice=self.community.voice.setdefault(room,set())
                if enabled:voice.add(peer.id)
                else:voice.discard(peer.id)
            self.room_send(room,f'* {caller.name} set {peer.name} {"+" if enabled else "-"}{"v" if field=="voiced" else "o"}.');self.room_info();return
        caller.send('/mode +m|-m | /mode +v|-v HANDLE | /mode +o|-o HANDLE')

    def safety(self,caller,cmd,arg):
        if cmd=='/ignore' and not arg:
            rows=list(self.stats.execute('SELECT target FROM caller_ignore WHERE caller=? ORDER BY target LIMIT 12',(caller.id,)))
            caller.send('IGNORED | '+(', '.join(x[0] for x in rows) or 'Nobody')+' | /unignore ID');return
        query,_,reason=arg.partition(' ') if cmd=='/report' else (arg,'','')
        target=self.community.resolve(caller,query)
        if not target:return
        if target==caller.id:caller.send('Choose another caller.');return
        if cmd=='/report':
            if not reason:caller.send('Use /report BOARD/ID REASON. Reports go to trusted hub moderation.');return
            with self.stats:self.stats.execute('INSERT INTO harassment_report(caller,target,reason) VALUES(?,?,?)',(caller.id,target,reason[:200]))
            self.room_send('staff',f'[STAFF] Report from {caller.id} about {target}: {reason[:160]}')
            caller.send('Report saved for hub moderation. Use /ignore ID to hide chat and PMs.');return
        with self.stats:
            if cmd=='/unignore':self.stats.execute('DELETE FROM caller_ignore WHERE caller=? AND target=?',(caller.id,target))
            elif self.stats.execute('SELECT count(*) FROM caller_ignore WHERE caller=?',(caller.id,)).fetchone()[0]<64:self.stats.execute('INSERT OR IGNORE INTO caller_ignore VALUES(?,?)',(caller.id,target))
            else:caller.send('Ignore list full (64). /unignore ID first.');return
        caller.send(('Ignoring ' if cmd=='/ignore' else 'Unignored ')+target+'.')
