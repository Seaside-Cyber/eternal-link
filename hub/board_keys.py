"""Hub-master-issued board credentials. Only digests are retained by the hub."""
import hashlib
import hmac
import re
import secrets

GUEST_BOARD = "web-guest"
SERVICE_BOARD = "eternal-link-bot"
GUEST_NAME_ERROR = "Use 1-24 letters, numbers, spaces, underscores or hyphens, starting with a letter or number."
GUEST_NAME_TAKEN = "That name is already in use. Choose another or leave it blank for a guest name."


def guest_name(value):
    """Validate the optional temporary display name; empty means auto-assign."""
    if not isinstance(value, str) or any(not 32 <= ord(char) <= 126 for char in value):
        raise ValueError(GUEST_NAME_ERROR)
    name = value.strip(" ")
    if name and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,23}", name):
        raise ValueError(GUEST_NAME_ERROR)
    return name


class BoardKeysMixin:
    def init_board_keys(self):
        self.stats.execute('CREATE TABLE IF NOT EXISTS board_key(board TEXT PRIMARY KEY, digest TEXT, enabled INTEGER NOT NULL DEFAULT 1)')
        with self.stats:
            for board,key in self.boards.items():self.stats.execute('INSERT OR IGNORE INTO board_key VALUES(?,?,1)',(board,hashlib.sha256(key.encode()).hexdigest()))
        for (board,) in self.stats.execute('SELECT board FROM board_key'):
            if board not in self.boards:self.boards[board]=''
            self.stats.execute('INSERT OR IGNORE INTO totals(board) VALUES(?)',(board,))
        self.stats.commit()

    def board_enabled(self,board):
        row=self.stats.execute('SELECT enabled FROM board_key WHERE board=?',(board,)).fetchone()
        return bool(row and row[0])

    def authenticate_board(self,board,key):
        if board == SERVICE_BOARD:return False
        if not isinstance(key,str) or not key.isascii() or not 32<=len(key)<=256:return False
        row=self.stats.execute('SELECT digest,enabled FROM board_key WHERE board=?',(board,)).fetchone()
        return bool(row and row[1] and hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(),row[0]))

    def board_registered(self, board):
        return board in (GUEST_BOARD,SERVICE_BOARD) or self.stats.execute("SELECT 1 FROM board_key WHERE board=?", (board,)).fetchone() is not None

    def store_board_digest(self, board, digest):
        self.stats.execute("INSERT OR REPLACE INTO board_key VALUES(?,?,1)", (board, digest))
        self.stats.execute("INSERT OR IGNORE INTO totals(board) VALUES(?)", (board,))

    def board_key_changed(self, board):
        self.boards.setdefault(board, "")
        for peer in list(self.online.values()):
            if peer.id.split("/")[0] == board:
                peer.send("Board authorization changed. Sysop setup required.")
                peer.writer.close()

    def board_key_admin(self,command,board):
        if command=='board-keys':return '\n'.join(name+': '+('enabled' if enabled else 'revoked') for name,enabled in self.stats.execute('SELECT board,enabled FROM board_key ORDER BY board'))
        if board in (GUEST_BOARD,SERVICE_BOARD):
            return "That service identity is reserved."
        if not re.fullmatch('[a-z0-9-]{1,20}',board):return 'Choose a board ID (1-20 lowercase letters, numbers or hyphens).'
        exists=self.board_registered(board)
        if command=='board-add' and exists:return 'Board exists. Use board-rotate to replace its key.'
        if command!='board-add' and not exists:return 'Unknown board.'
        if command=='board-revoke':
            with self.stats:self.stats.execute('UPDATE board_key SET enabled=0 WHERE board=?',(board,))
            result='Board revoked: '+board+'. Existing links disconnected.'
        else:
            key=secrets.token_hex(32)
            with self.stats:
                self.store_board_digest(board, hashlib.sha256(key.encode()).hexdigest())
            result='Board '+board+' key (shown once; store privately): '+key
        # Rotation and revocation invalidate active board sockets as well as future logins.
        self.board_key_changed(board)
        return result

    def client_label(self,caller):
        version=getattr(caller,'client_version','')
        if not version:return 'Unknown'
        kind=getattr(caller,'client_type','') or 'Unknown client'
        if kind=='Traditional door':kind=re.sub('[^A-Za-z0-9 .-]','',str(self.profiles.get(caller.id.split('/')[0],{}).get('platform') or 'Traditional'))[:18]+' door'
        build=getattr(caller,'client_build','')
        return kind+' '+version+(' ['+build+']' if build else '')

    def link_status(self,caller,arg=""):
        role=self.stats.execute('SELECT role FROM board_role WHERE caller=?',(caller.id,)).fetchone()
        network=self.community.operator(caller,{})
        if not network and (not role or role[0]!='sysop'):
            caller.send('Hub-verified Board Sysop or Network Staff required for /linkstatus.');return
        import time
        day=time.strftime('%Y-%m-%d',time.gmtime());board=caller.id.split('/')[0]
        names=sorted(name for name in self.boards if self.board_enabled(name))
        active={name:sum(p.id.startswith(name+'/') for p in self.online.values()) for name in names}
        ghosts={name:self.stats.execute('SELECT count(*) FROM ghost WHERE presence_until>unixepoch() AND caller LIKE ?',(name+'/%',)).fetchone()[0] for name in names}
        pages=max(1,(len(names)+2)//3);page=min(max(1,int(arg) if arg.isdigit() else 1),pages)
        uptime=int(time.monotonic()-self.started);hours,seconds=divmod(uptime,3600)
        lines=[f'HUB | Uptime {hours}h {seconds//60}m | IRC relay: {self.relay_status or "unknown"}',
               f'Boards linked*: {sum(n>0 for n in active.values())} | Active: {len(self.online)} | Your board: {active.get(board,0)}',
               f'Ghosts: {sum(ghosts.values())} (your board {ghosts.get(board,0)}) | Active = caller sessions',
               'CONNECTED BOARDS | '+str(page)+'/'+str(pages),
               'Board / platform                      Link       Active Ghost']
        for name in names[(page-1)*3:page*3]:
            profile=self.profiles.get(name,{})
            label=re.sub('[^ -~]','',str(profile.get('name',name)))[:21]
            platform=re.sub('[^ -~]','',str(profile.get('platform','unavailable')))[:12]
            lines.append(f'{label:<21} {platform:<12} {"ACTIVE" if active[name] else "UNKNOWN":<10} {active[name]:>4} {ghosts[name]:>5}')
            seen=self.stats.execute('SELECT last_entry,last_event FROM board_observation WHERE board=?',(name,)).fetchone()
            lines.append('  Last caller entry UTC: '+(seen[0] if seen and seen[0] else 'unavailable'))
        while len(lines)<11:lines.append('')
        scope='' if network else ' AND board=?';args=(day,) if network else (day,board)
        today=self.stats.execute('SELECT coalesce(sum(sessions),0),coalesce(sum(messages),0),coalesce(sum(actions),0) FROM day_totals WHERE day=?'+scope,args).fetchone()
        users=self.stats.execute('SELECT count(*) FROM day_caller WHERE day=?'+('' if network else ' AND caller LIKE ?'),(day,) if network else (day,board+'/%')).fetchone()[0]
        lines += ['ACTIVITY | '+day+' UTC | '+('network' if network else 'your board'),
                  f'Entries: {today[0]} | Unique callers: {users}',
                  f'Room messages: {today[1]} | Actions: {today[2]} | PMs excluded',
                  '* Caller links only; no board heartbeat. Zero callers = UNKNOWN.']
        board_rows=[]
        for name in names[(page-1)*3:page*3]:
            profile=self.profiles.get(name,{})
            seen=self.stats.execute('SELECT last_entry FROM board_observation WHERE board=?',(name,)).fetchone()
            board_rows.append(dict(name=re.sub('[^ -~]','',str(profile.get('name') or name))[:21],platform=re.sub('[^ -~]','',str(profile.get('platform') or 'unavailable'))[:12],state='Active' if active[name] else 'Unknown',active=active[name],ghosts=ghosts[name],client_versions=sorted({self.client_label(p) for p in self.online.values() if p.id.startswith(name+'/')}),last_entry=seen[0] if seen and seen[0] else 'unavailable'))
        dashboard=dict(client=self.client_label(caller),linked=sum(n>0 for n in active.values()),active=len(self.online),own=active.get(board,0),ghosts=sum(ghosts.values()),own_ghosts=ghosts.get(board,0),uptime=f'{hours}h {seconds//60}m',relay=self.relay_status or 'unknown',boards=board_rows,window=day+' UTC',scope='network' if network else 'your board',entries=today[0],unique=users,messages=today[1],actions=today[2])
        lines=['CLIENT VERSION | '+self.client_label(caller)]+lines[:14]
        self.menu(caller,'LinkStatus' ,'SYSOP DASHBOARD',lines,[dict(key='R',label='Refresh',command='/linkstatus '+str(page)),dict(key='P',label='Previous',command='/linkstatus '+str(max(1,page-1))),dict(key='N',label='Next',command='/linkstatus '+str(min(pages,page+1)))],page,pages,dashboard=dashboard)
