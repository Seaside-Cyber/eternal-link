"""Authenticated presence, appearance and public profile presentation."""
import json,re,time

class LoungeMixin:
    def init_lounge(self):
        for table,columns in {'caller_profile':{'city':"TEXT NOT NULL DEFAULT ''",'region':"TEXT NOT NULL DEFAULT ''",'country':"TEXT NOT NULL DEFAULT ''",'public_link':"TEXT NOT NULL DEFAULT ''",'link_choice':"TEXT NOT NULL DEFAULT ''"},'ghost':{'presence_until':'INTEGER NOT NULL DEFAULT 0'}}.items():
            existing={row[1] for row in self.stats.execute('PRAGMA table_info('+table+')')}
            for name,definition in columns.items():
                if name not in existing:self.stats.execute('ALTER TABLE '+table+' ADD COLUMN '+name+' '+definition)
        self.stats.execute('CREATE TABLE IF NOT EXISTS caller_appearance(caller TEXT PRIMARY KEY, sidebar INTEGER NOT NULL DEFAULT 1)')
        # Keep the original two-column preference schema usable by rollback builds.
        if 'sidebar' in {row[1] for row in self.stats.execute('PRAGMA table_info(caller_preference)')}:
            self.stats.execute('INSERT OR IGNORE INTO caller_appearance SELECT caller,sidebar FROM caller_preference')
            self.stats.execute('CREATE TABLE caller_preference_compat(caller TEXT PRIMARY KEY,layout TEXT)')
            self.stats.execute('INSERT INTO caller_preference_compat SELECT caller,layout FROM caller_preference')
            self.stats.execute('DROP TABLE caller_preference')
            self.stats.execute('ALTER TABLE caller_preference_compat RENAME TO caller_preference')
        self.stats.commit()

    def self_presence(self,caller):
        self.ui_send(caller,type='self',id=caller.id,status=caller.status,away=caller.away is not None,note=caller.away or '')

    def active(self,caller):
        if caller.away is not None:
            caller.away=None;caller.away_since=None;self.room_info()

    def appearance(self,caller,arg=''):
        layout=None;sidebar=None;parts=arg.split()
        if parts and parts[0]=='sidebar':
            if len(parts)!=2 or parts[1] not in {'show','hide'}:caller.send('/settings sidebar show|hide');return
            sidebar=parts[1]=='show'
        elif arg:
            match=re.fullmatch(r'(?:layout )?(switchboard|corner-booth|night-shift|reset|default)(?: sidebar (show|hide))?',arg.lower().replace('corner booth','corner-booth').replace('night shift','night-shift'))
            if not match:caller.send('/settings layout switchboard|corner-booth|night-shift [sidebar show|hide]');return
            layout='switchboard' if match[1] in {'reset','default'} else match[1]
            sidebar=True if match[1] in {'reset','default'} else None
            if match[2]:sidebar=match[2]=='show'
        if arg:
            with self.stats:
                self.stats.execute('INSERT OR IGNORE INTO caller_preference(caller,layout) VALUES(?,?)',(caller.id,'switchboard'))
                if layout is not None:self.stats.execute('UPDATE caller_preference SET layout=? WHERE caller=?',(layout,caller.id))
                if sidebar is not None:self.stats.execute('INSERT INTO caller_appearance VALUES(?,?) ON CONFLICT(caller) DO UPDATE SET sidebar=excluded.sidebar',(caller.id,int(sidebar)))
        row=self.stats.execute('SELECT p.layout,coalesce(a.sidebar,1) FROM caller_preference p LEFT JOIN caller_appearance a ON a.caller=p.caller WHERE p.caller=?',(caller.id,)).fetchone()
        selected=row[0] if row and row[0] in {'switchboard','corner-booth','night-shift'} else 'switchboard'
        visible=not row or row[1]!=0
        self.ui_send(caller,type='preference',layout=selected,sidebar=visible)
        caller.send('SETTINGS | Layout: '+selected+' | Sidebar: '+('show' if visible else 'hide'))

    def public_profile(self,caller,arg=''):
        fields={'bio':240,'status':64,'city':40,'region':40,'country':40,'public_link':200,'link_choice':10}
        key,_,value=arg.partition(' ')
        preview=key=='preview' and getattr(caller,'profile_stage',None) is not None
        if not arg and getattr(caller,'lounge_ui',False):key='edit'
        if key=='state':key='region';arg='region '+value
        if not getattr(caller,'lounge_ui',False) and key not in {'edit','save','cancel','city','region','country','public_link'}:return self.community.profile(caller,arg,self.online,self.private,self.public)
        if key=='edit':
            if not hasattr(caller,'profile_stage') or caller.profile_stage is None:
                row=self.stats.execute('SELECT '+','.join(fields)+' FROM caller_profile WHERE id=?',(caller.id,)).fetchone()
                caller.profile_stage=dict(zip(fields,row))
            field,_,content=value.partition(' ')
            if field:
                if field not in fields or not content:caller.send('Choose a profile field and a value, or - to clear.');return
                content='' if content=='-' else content[:fields[field]]
                if field=='public_link' and content and not re.fullmatch(r'https://[A-Za-z0-9.-]+(?:[/?#][^\s]*)?',content):caller.send('Use an HTTPS website/social link.');return
                if field=='link_choice' and content not in {'','website','social','custom'}:caller.send('Choose website, social or custom.');return
                caller.profile_stage[field]=content
                if field=='public_link':caller.profile_stage['link_choice']='custom'
            self.profile_editor(caller);return
        if key in {'save','cancel'}:
            stage=getattr(caller,'profile_stage',None)
            if key=='save' and stage is not None:
                with self.stats:self.stats.execute('UPDATE caller_profile SET '+','.join(name+'=?' for name in fields)+' WHERE id=?',tuple(stage[name] for name in fields)+(caller.id,))
                caller.status=stage['status'];self.room_info()
            caller.profile_stage=None;arg=caller.id
            if getattr(caller,'entry_ui',False):
                self.ui_send(caller,type='profile_done');return
        elif key in {'city','region','country','public_link'} and value:
            caller.profile_stage=None;self.public_profile(caller,'edit '+arg);self.public_profile(caller,'save');return
        elif key in {'bio','status'} and value:
            caller.profile_stage=None;self.public_profile(caller,'edit '+arg);self.public_profile(caller,'save');return
        elif key in {'location','website','link'} and value:
            self.community.profile(caller,arg,self.online,self.private,self.public);return
        if preview:arg=caller.id
        parsed=self.community.page_args(arg)
        if parsed is None:caller.send('Use /profile HANDLE or /profile edit.');return
        query,page=parsed
        if query and '/' not in query:
            matches=[(account,handle) for account,handle in self.stats.execute('SELECT id,handle FROM caller_profile ORDER BY id') if query.casefold() in {handle.casefold(),handle.rsplit('@',1)[0].casefold()}]
            if len(matches)>1 and caller.menus:
                pages=max(1,(len(matches)+5)//6);page=min(max(1,page),pages);batch=matches[(page-1)*6:page*6]
                self.menu(caller,'ProfileChoose','CHOOSE A PUBLIC PROFILE',['Ambiguous handle. Select the home BBS/account:']+[str(i)+' '+handle+' ('+account+')' for i,(account,handle) in enumerate(batch,1)],[dict(key=str(i),label=handle,command='/profile '+account) for i,(account,handle) in enumerate(batch,1)],page,pages,page_command='/profile '+query+' --page ');return
        target=self.community.resolve(caller,query or caller.id)
        if not target:return
        columns=('handle','bio','status','city','region','country','public_link','link_choice','website','link','location')
        row=self.stats.execute('SELECT '+','.join(columns)+' FROM caller_profile WHERE id=?',(target,)).fetchone();card=dict(zip(columns,row));peer=self.online.get(target)
        if preview:card.update(caller.profile_stage)
        choice=card['link_choice']
        if choice=='website':url=card['website']
        elif choice=='social':url=card['link']
        elif choice=='custom':url=card['public_link']
        else:url=(card['website'] or card['link']) if not(card['website'] and card['link']) else ''

        data=dict(preview=preview,id=target,name=card['handle'],board=target.split('/')[0],bio=card['bio'],status=card['status'],city=card['city'],region=card['region'],country=card['country'],url=url,legacy_location=card['location'],choose_link=bool(card['website'] and card['link'] and not choice),own=target==caller.id,away=bool(peer and peer.away is not None),away_note=peer.away if peer and peer.away else '',presence=self.community.presence(caller,peer,self.private,self.public),session=self.community.duration(time.monotonic()-peer.session_started) if peer else 'offline',roles=self.community.badges(target))
        if getattr(caller,'lounge_ui',False):
            import textwrap
            lines=['ID: '+target+' | Board: '+data['board']]
            for label,value in [('Status (public)',data['status']),('Bio (public)',data['bio']),('City',data['city']),('State/Province',data['region']),('Country',data['country']),('Website or social link',data['url']),('Previous location',data['legacy_location']),('Current session',data['session']),('Verified roles',data['roles'])]:
                if value:lines.extend(textwrap.wrap(label+': '+value,74))
            lines.append('Cumulative logged-on time: unavailable.')
            pages=max(1,(len(lines)+11)//12);page=min(max(1,page),pages)
            self.menu(caller,'Profile','PROFILE / '+card['handle'],lines[(page-1)*12:page*12],[dict(key='E',label='Return to editor' if preview else 'Edit profile',command='/profile edit')] if data['own'] else [],page,pages,profile=data,page_command='/profile '+target+' --page ')
        else:
            caller.send('PROFILE | '+card['handle']+' | Board: '+data['board'])
            for label,content in [('Status (public)',data['status']),('Bio (public)',data['bio']),('City',data['city']),('State/Province',data['region']),('Country',data['country']),('Website or social link',url),('Previous location',card['location']),('Presence',data['presence']),('Current session',data['session']),('Verified roles',data['roles'])]:
                if content:self.community.public_text(caller,label,content)
            caller.send('Cumulative logged-on time: unavailable. /profile edit to stage changes.')

    def profile_editor(self,caller):
        fields=[('bio','Bio'),('status','Status'),('city','City'),('region','State/Province'),('country','Country'),('public_link','Website or social link')]
        lines=['PUBLIC PROFILE / staged; Save commits, Cancel discards.','Select a field, append its value, Enter to stage. Use - to clear.','']
        choices=[]
        for i,(name,label) in enumerate(fields,1):
            lines.append(str(i)+' '+label+': '+(caller.profile_stage[name] or '(not set)'))
            choices.append(dict(key=str(i),label=label,command='/profile edit '+name+' ',edit=True))
        old=self.stats.execute('SELECT website,link,location FROM caller_profile WHERE id=?',(caller.id,)).fetchone()
        if old[0] and old[1]:
            lines += ['W Display previous website / L Display previous social link','Stored website and social link are preserved.']
            choices += [dict(key='W',label='Use website',command='/profile edit link_choice website'),dict(key='L',label='Use social link',command='/profile edit link_choice social')]
        if old[2]:lines.append('Previous location retained: '+old[2])
        lines += ['P Preview card / S Save profile / C Cancel edits','Selected link: '+(caller.profile_stage['link_choice'] or 'automatic / choose if both exist')]
        choices += [dict(key='P',label='Preview card',command='/profile preview'),dict(key='S',label='Save',command='/profile save'),dict(key='C',label='Cancel',command='/profile cancel')]
        self.menu(caller,'ProfileEdit','EDIT YOUR PUBLIC PROFILE',lines,choices)

    def lounge_command(self,caller,text):
        cmd,_,arg=text.partition(' ');arg=arg.strip()
        if cmd in {'/active','/sidebar','/profile'}:caller.last_activity=time.monotonic()
        if self.gathering_command(caller,cmd,arg):return True
        if cmd=='/active':self.active(caller);return True
        if cmd=='/sidebar':
            row=self.stats.execute('SELECT sidebar FROM caller_appearance WHERE caller=?',(caller.id,)).fetchone()
            if arg not in {'','hide','show'}:caller.send('/sidebar [hide|show]');return True
            visible=arg=='show' if arg else bool(row and row[0]==0)
            self.appearance(caller,'sidebar '+('show' if visible else 'hide'));return True
        if cmd=='/profile':self.public_profile(caller,arg);return True
        if caller.away is not None and text and (not text.startswith('/') or cmd in {'/me','/hug','/wave','/coffee','/cheer','/highfive'}):self.active(caller)
        return False

    def expire_presence(self):
        with self.stats:
            changed=self.stats.execute('UPDATE ghost SET presence_until=0 WHERE presence_until>0 AND presence_until<=?',(int(time.time()),)).rowcount
        if changed:self.room_info()
