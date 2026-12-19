"""Dialtone: hub-owned, public-room community host and channel service."""
import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import random
import re
import time

import host_content as content
from host_feed import clean, fetch_feed, public_https
from rooms import BUILTINS

BOT_BOARD = 'eternal-link-bot'
BOT_ID = BOT_BOARD + '/dialtone'
BOT_NAME = 'Dialtone@' + BOT_BOARD
ROOMS = tuple(room for room in BUILTINS if room != 'irc')
REGIONS = ('north america', 'south america', 'europe', 'africa', 'asia', 'oceania', 'caribbean')
INTERESTS = {
    'retro': r'\b(dos|amiga|commodore|atari|486|retro|floppy|hardware|computer)\b',
    'ansi': r'\b(ansi|ascii|artpack|artist|textmode)\b',
    'doors': r'\b(lord|tradewars|door games?|lunatix|bre)\b',
    'majormud': r'\b(majormud|megamud|mud|quest|bard|warrior)\b',
    'off-topic': r'\b(music|movie|arcade|vhs|cassette|album|film|nintendo)\b',
    'lobby': r'\b(bbs|modem|sysop|fidonet|synchronet|mystic|worldgroup)\b',
}
DEFAULT_FEEDS = (
    'https://github.com/Seaside-Cyber/eternal-link/releases.atom',
    'https://forum.16colo.rs/latest.rss',
    'https://www.telnetbbsguide.com/feed/',
    'https://github.com/SynchronetBBS/sbbs/releases.atom',
)
DEFAULTS = {'enabled': '0', 'auto': '1', 'greet': '1', 'interval': '10', 'crowd': '3', 'rooms': ','.join(ROOMS)}
COMMANDS = {'!bot', '!joke', '!topic', '!news', '!bbs', '!site', '!holiday', '!art'}


class Dialtone:
    def __init__(self, hub, clock=time.monotonic, today=lambda: datetime.now(ZoneInfo("America/New_York")).date()):
        self.hub, self.db, self.clock, self.today = hub, hub.stats, clock, today
        self.last_activity, self.last_post, self.last_greet, self.last_reply = {}, {}, {}, {}
        self.last_choice = {}
        self.next_feed = 0
        self.feed_task = None
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS bot_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bot_master(caller TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS bot_content(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '', text TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', day TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS bot_interest(topic TEXT PRIMARY KEY, score INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS bot_region(caller TEXT PRIMARY KEY, region TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bot_source(id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, last_check TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS bot_headline(source INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL, PRIMARY KEY(source,url));
        ''')
        with self.db:
            fresh = self.db.execute("SELECT 1 FROM bot_settings WHERE key='seeded'").fetchone() is None
            self.db.executemany('INSERT OR IGNORE INTO bot_settings VALUES (?,?)', DEFAULTS.items())
            if fresh:
                items = [('greeting', '', s, '', '') for s in content.GREETINGS]
                items += [('joke', '', s, '', '') for s in content.JOKES]
                items += [('topic', room, s, '', '') for room, prompts in content.TOPICS.items() for s in prompts]
                items += [('site', '', text, url, '') for text, url in content.SITES]
                items += [('bbs', '', s, '', '') for s in content.BOARDS]
                items += [('holiday', '', cheer, name, day) for day, name, cheer in content.HOLIDAYS]
                self.db.executemany('INSERT INTO bot_content(kind,topic,text,url,day) VALUES (?,?,?,?,?)', items)
                self.db.executemany("INSERT INTO bot_source(url) VALUES (?)", ((url,) for url in DEFAULT_FEEDS))
                self.db.execute("INSERT INTO bot_settings VALUES ('seeded','1')")
            if not self.db.execute("SELECT 1 FROM bot_settings WHERE key='dj_voice'").fetchone():
                if not fresh:
                    self.db.executemany("UPDATE bot_content SET text=? WHERE kind='greeting' AND topic='' AND url='' AND day='' AND text=?",
                                        ((new, old) for old, new in content.GREETING_UPDATES))
                self.db.execute("INSERT INTO bot_settings VALUES ('dj_voice','1')")

    def setting(self, key):
        return self.db.execute('SELECT value FROM bot_settings WHERE key=?', (key,)).fetchone()[0]

    def set(self, key, value):
        with self.db:
            self.db.execute('UPDATE bot_settings SET value=? WHERE key=?', (value, key))

    def master(self, caller):
        return not getattr(caller, 'web_guest', False) and self.db.execute('SELECT 1 FROM bot_master WHERE caller=?', (caller.id,)).fetchone() is not None

    def active(self, room):
        return (self.setting('enabled') == '1' and room in self.setting('rooms').split(',')
                and room in ROOMS and room in self.hub.public and room not in self.hub.relay_routes
                and not self.hub.network_control.blocked(BOT_BOARD))

    def humans(self, room):
        return [c for c in self.hub.online.values() if c.room == room and c.id.split('/')[0] != 'eternal-irc'
                and c.away is None and self.hub.room_access(c, room)]

    def quiet(self, room):
        return room in self.hub.community.quiet

    def say(self, room, message, *, force=False):
        if not self.active(room) or (self.quiet(room) and not force) or not self.humans(room):
            return False
        # Bot output is marked as a service, never sent to IRC or to a private room.
        text = clean(message, 280)
        if not text:
            return False
        self.hub.room_send(room, f'<{BOT_NAME}> {text}')
        self.last_post[room] = self.clock()
        return True

    def choose(self, kind, rows):
        if not rows:
            return None
        alternatives = [row for row in rows if row != self.last_choice.get(kind)] or rows
        result = random.choice(alternatives)
        self.last_choice[kind] = result
        return result

    def items(self, kind, topic=None):
        if topic is None:
            return self.db.execute('SELECT text,url,day FROM bot_content WHERE kind=? ORDER BY id', (kind,)).fetchall()
        return self.db.execute('SELECT text,url,day FROM bot_content WHERE kind=? AND topic=? ORDER BY id', (kind,topic)).fetchall()

    def segue(self, kind, message, intros):
        """Introduce a segment without cutting off its content or URL."""
        intro = self.choose('segue:'+kind, intros)
        return f'{intro} {message}' if len(intro)+1+len(message) <= 280 else message

    def topic(self, room):
        if room == 'lobby' and random.random() < .4:
            ranked = self.db.execute('SELECT topic,score FROM bot_interest ORDER BY score DESC LIMIT 3').fetchall()
            if ranked:
                room = random.choices([r[0] for r in ranked], weights=[min(r[1], 50) for r in ranked])[0]
        pick = self.choose('topic:'+room, self.items('topic', room) or self.items('topic','lobby'))
        prompt = pick[0] if pick else 'What is everyone working on today?'
        return self.segue('topic',prompt,content.TOPIC_INTROS)

    def news(self):
        today = self.today()
        first = (today - timedelta(days=45)).isoformat()
        last = today.isoformat()
        manually = self.db.execute("SELECT day,text,url FROM bot_content WHERE kind='news' AND day BETWEEN ? AND ?", (first,last)).fetchall()
        feeds = self.db.execute('SELECT h.day,h.title,h.url FROM bot_headline h JOIN bot_source s ON s.id=h.source WHERE s.enabled=1 AND h.day BETWEEN ? AND ?', (first,last)).fetchall()
        items = sorted(set(manually + feeds), reverse=True)[:12]
        pick = self.choose('news', items)
        if not pick:
            return 'Quiet at the news desk for now. For the latest scene news, tune to https://scene.eternalbbs.com/ or ask !site.'
        return self.segue('news',f'Scene brief ({pick[0]}): {pick[1]} | {pick[2]}',content.NEWS_INTROS)

    def holiday(self):
        now = self.today()
        upcoming = []
        for year in (now.year, now.year+1):
            for cheer, name, day in self.items('holiday'):
                try:
                    event = date.fromisoformat(f'{year}-{day}')
                except ValueError:
                    continue
                if 0 <= (event-now).days <= 14:
                    upcoming.append((event,name,cheer))
            nov = date(year,11,1); thanksgiving = nov + timedelta(days=(3-nov.weekday())%7+21)
            if 0 <= (thanksgiving-now).days <= 14:
                upcoming.append((thanksgiving,'Thanksgiving (US)','Happy Thanksgiving to our US callers. Grateful for every connection!'))
        if not upcoming:
            return 'Nothing coming up on the studio calendar in the next two weeks. Any local traditions to share?'
        event, name, cheer = min(upcoming)
        return cheer if event == now else f'A note from the studio calendar: {name} is coming up on {event:%b %d}. Any holiday plans or retro traditions?'

    def response(self, caller, question):
        lower = question.casefold()
        if re.search(r'\b(joke|funny|laugh)\b',lower): return self.feature('joke',caller.room)
        if re.search(r'\b(news|headline|updates)\b',lower): return self.news()
        if re.search(r'\b(holiday|christmas|thanksgiving|halloween|new year)\b',lower): return self.holiday()
        if caller.room == 'help':
            for pattern, reply in content.HELP_RESPONSES:
                if re.search(pattern,lower): return reply
            return 'Tell me the program, operating system, and exact error. Leave out passwords and keys. I can suggest basic checks, or a sysop may be able to help.'
        for pattern, replies in content.CONVERSATION:
            if re.search(pattern, lower): return self.choose('reply:'+pattern,list(replies))
        return self.choose('conversation', [
            'The mic is yours. What got you interested in that?',
            "Let's hear a little more from the caller. Is this an old favorite or a recent discovery?",
            "Studio's listening. What happened next?",
            "Sounds like we've got a story on the line. What do you like most about it?",
        ])

    def feature(self, kind, room):
        if kind == 'topic': return self.topic(room)
        if kind == 'news': return self.news()
        if kind == 'holiday': return self.holiday()
        if kind in {'joke','site','bbs'}:
            item = self.choose(kind, self.items(kind))
            if not item: return 'Nothing in that part of the studio library yet.'
            message = item[0] + (' | '+item[1] if item[1] else '')
            intros = {'joke':content.JOKE_INTROS,'site':content.SITE_INTROS,'bbs':content.BOARD_INTROS}
            return self.segue(kind,message,intros[kind])
        return 'You are tuned to Dialtone, your automated Eternal Link host. The lines are open: !joke, !topic, !news, !bbs, !site, !holiday, or @Dialtone followed by a question.'

    def entry(self, caller, room):
        if not self.active(room) or self.quiet(room) or caller.id.startswith('eternal-irc/'):
            return
        now = self.clock()
        self.last_activity[room] = now
        caller.send('Dialtone [BOT] on the air. Say @Dialtone hello or type !bot. Try !art in #ansi.')
        if self.setting('greet') != '1' or now - self.last_post.get(room,-1e9) < 45:
            return
        # Guests can reconnect with new identities, so the room cooldown applies to all greetings.
        self.last_greet = {key: stamp for key, stamp in self.last_greet.items() if now-stamp < 1800}
        if caller.id in self.last_greet or len(self.humans(room)) > int(self.setting('crowd')):
            return
        pick = self.choose('greeting', self.items('greeting'))
        name = caller.name.rsplit('@',1)[0]
        if pick and self.say(room, pick[0].replace('{name}',name)):
            self.last_greet[caller.id] = now

    def observe(self, caller, text):
        room = caller.room
        if not self.active(room) or self.quiet(room) or caller.id.startswith('eternal-irc/'):
            return
        self.last_activity[room] = self.clock()
        # Learn only aggregate interests from a fixed vocabulary. Never store text,
        # personal details, IP addresses, or per-caller conversation histories.
        topics = [topic for topic,pattern in INTERESTS.items() if re.search(pattern,text,re.I)]
        with self.db:
            for topic in topics:
                self.db.execute('INSERT INTO bot_interest VALUES (?,1) ON CONFLICT(topic) DO UPDATE SET score=min(score+1,10000)', (topic,))
        addressed = re.match(r'^@?dialtone(?:[:, ]+)(.*)$',text,re.I)
        if addressed and self.answer_allowed(caller):
            self.say(room,self.response(caller,addressed[1]))
        elif len(self.humans(room)) == 1 and ('?' in text or re.search(r'\b(hi|hey|hello|howdy|yo|good morning|good evening|anyone here|lonely)\b',text,re.I)) and self.answer_allowed(caller):
            self.say(room,self.response(caller,text))

    def answer_allowed(self, caller):
        now = self.clock(); room = caller.room
        if not self.active(room) or self.quiet(room):
            return False
        if now - self.last_reply.get(caller.id,-1e9) < 5 or (room in self.last_reply and now-self.last_reply[room] < 2):
            caller.send('Dialtone: one moment, please.'); return False
        self.last_reply = {key: stamp for key,stamp in self.last_reply.items() if now-stamp < 60}
        self.last_reply[caller.id] = now
        self.last_reply[room] = now
        return True

    def art(self, caller, arg):
        if caller.room != 'ansi':
            caller.send('Join #ansi to use the ANSI gallery.'); return
        if arg in ('','list'):
            caller.send('ANSI gallery | ' + ' | '.join(f'{key}: {title}' for key,(title,_) in content.ART.items()))
            for key,(credit,_,_,_) in content.ARCHIVE_ART.items(): caller.send(f'  {key}: {credit}')
            caller.send('Use !art NAME to display. Browsers receive the full archive image; terminals see a compact preview.'); return
        key = arg.removeprefix('show ').strip().lower()
        if key not in content.ART and key not in content.ARCHIVE_ART:
            caller.send('Unknown art ID. Use !art list.'); return
        if not self.answer_allowed(caller): return
        if self.clock()-self.last_post.get('art',-1e9) < 60:
            caller.send('Please give the gallery a minute between showings.');return
        if key in content.ARCHIVE_ART:
            credit, image, source, rows=content.ARCHIVE_ART[key]
            self.say('ansi',f'ANSI gallery: {credit} | Full art: {source}')
            for peer in self.hub.online.values():
                if 'ansi' not in peer.rooms or not self.hub.room_access(peer,'ansi'):continue
                if getattr(peer,'web_login',False) and peer.ui:
                    self.hub.ui_send(peer,type='art',room='#ansi',title=credit,image=image,source=source)
                else:
                    for row in rows:
                        line=f'<{BOT_NAME}> {row}'
                        peer.send(line if peer.room=='ansi' else '[ROOM #ansi] '+line)
        else:
            title, rows=content.ART[key]
            self.say('ansi',f'ANSI gallery: {title} (original Eternal Link miniature)')
            for row in rows:
                self.hub.room_send('ansi',f'<{BOT_NAME}> {row}')
        self.last_post['art']=self.clock()

    def command(self, caller, cmd, arg):
        if cmd == '/bot':
            op,_,value = arg.partition(' ')
            if op == 'region':
                self.region(caller,value);return True
            if op in ('','help'):
                caller.send(self.feature('bot',caller.room))
                caller.send('/bot region [REGION|clear] (optional coarse region, no location detection).')
                if self.master(caller): caller.send('Bot master: /bot controls')
                return True
            if op == 'chat':
                if self.answer_allowed(caller): self.say(caller.room,self.response(caller,value))
                return True
            if not self.master(caller):
                caller.send('Only a designated Dialtone bot master may use those controls.');return True
            self.manage(caller,op,value);return True
        if cmd in COMMANDS or cmd == '/art':
            if cmd in ('!art','/art'):
                if self.active(caller.room): self.art(caller,arg)
                else: caller.send('Dialtone is unavailable in this room.')
            elif not self.active(caller.room): caller.send('Dialtone is unavailable in this room.')
            elif self.answer_allowed(caller): self.say(caller.room,self.feature(cmd[1:],caller.room))
            return True
        return False

    def region(self, caller, value):
        value=value.strip().lower()
        if getattr(caller,'web_guest',False): caller.send('A BBS account is required to save a coarse region.');return
        if not value:
            row=self.db.execute('SELECT region FROM bot_region WHERE caller=?',(caller.id,)).fetchone()
            caller.send('Saved region: '+(row[0] if row else 'None')+'. Options: '+', '.join(REGIONS)+'.');return
        if value not in (*REGIONS,'clear'): caller.send('Choose a broad region: '+', '.join(REGIONS)+', or clear.');return
        with self.db:
            if value=='clear': self.db.execute('DELETE FROM bot_region WHERE caller=?',(caller.id,))
            else: self.db.execute('INSERT OR REPLACE INTO bot_region VALUES (?,?)',(caller.id,value))
        caller.send('Region cleared.' if value=='clear' else 'Coarse region saved. No street, city or IP information is collected.')

    def status(self):
        settings=', '.join(f'{key}={self.setting(key)}' for key in DEFAULTS)
        counts=', '.join(f'{kind}: {n}' for kind,n in self.db.execute('SELECT kind,count(*) FROM bot_content GROUP BY kind'))
        return [f'Dialtone | {settings}', 'Library: '+counts, 'Bot masters: '+', '.join(row[0] for row in self.db.execute('SELECT caller FROM bot_master ORDER BY caller'))]

    def manage(self, caller, op, value):
        if op == 'controls':
            for line in ('/bot status | /bot on | /bot off | /bot auto on|off | /bot greet on|off',
                         '/bot interval MINUTES | /bot crowd COUNT | /bot rooms lobby,retro,...',
                         '/bot list KIND [PAGE] | /bot add KIND TEXT | /bot remove ID',
                         'Kinds: greeting, joke, topic, site, bbs, news, holiday, sources, learning',
                         'topic: ROOM | TEXT; site: TEXT | HTTPS_URL; news: YYYY-MM-DD | HEADLINE | HTTPS_URL',
                         'holiday: MM-DD | NAME | GREETING; greeting may include {name}',
                         '/bot sourceadd HTTPS_FEED | /bot sourceon ID | /bot sourceoff ID | /bot sourceremove ID',
                         '/bot refresh | /bot say ROOM TEXT | /bot brief ROOM | /bot clearlearning'):
                caller.send(line)
            return
        if op == 'status':
            for line in self.status(): caller.send(line)
            return
        try:
            result=self.change(op,value)
        except (ValueError,TypeError) as error:
            caller.send(str(error));return
        for line in result: caller.send(line)

    def change(self,op,value):
        value=value.strip()
        if op in ('on','off'):
            self.set('enabled','1' if op=='on' else '0'); self.hub.room_info();return ['Dialtone '+('enabled.' if op=='on' else 'disabled.')]
        if op in ('greet','auto') and value in ('on','off'):
            self.set(op,'1' if value=='on' else '0');return [f'{op}: {value}']
        if op in ('interval','crowd'):
            maximum=120 if op=='interval' else 20; minimum=2 if op=='interval' else 1
            if not value.isdecimal() or not minimum<=int(value)<=maximum: raise ValueError(f'Choose {minimum}-{maximum}.')
            self.set(op,value);return [f'{op}: {value}']
        if op=='rooms':
            rooms=list(dict.fromkeys(value.lower().replace('#','').replace(' ','').split(',')))
            if not rooms or any(r not in ROOMS for r in rooms): raise ValueError('Choose from '+', '.join(ROOMS))
            self.set('rooms',','.join(rooms));self.hub.room_info();return ['Rooms saved.']
        if op=='list':
            kind,_,page=value.partition(' ');aliases={'topics':'topic','jokes':'joke','sites':'site','greetings':'greeting','holidays':'holiday'};kind=aliases.get(kind,kind)
            offset=(max(1,int(page))-1)*10 if page.isdecimal() else 0
            if kind=='sources': rows=self.db.execute('SELECT id,url,enabled,last_check,result FROM bot_source ORDER BY id LIMIT 10 OFFSET ?', (offset,)).fetchall()
            elif kind=='learning': rows=self.db.execute('SELECT topic,score FROM bot_interest ORDER BY score DESC').fetchall()
            else: rows=self.db.execute('SELECT id,topic,day,text,url FROM bot_content WHERE kind=? ORDER BY id LIMIT 10 OFFSET ?', (kind,offset)).fetchall()
            return [' | '.join(str(v) for v in row if v!='') for row in rows] or ['No entries.']
        if op=='add':
            kind,_,raw=value.partition(' ');parts=[part.strip() for part in raw.split('|')];topic=url=day=''
            if kind=='topic' and len(parts)==2 and parts[0] in ROOMS: topic,text=parts
            elif kind=='news' and len(parts)==3: day,text,url=parts;day=date.fromisoformat(day).isoformat();public_https(url)
            elif kind=='holiday' and len(parts)==3: day,url,text=parts;day=date.fromisoformat('2000-'+day).strftime('%m-%d')
            elif kind=='site' and len(parts)==2: text,url=parts;public_https(url)
            elif kind in ('joke','greeting','bbs') and len(parts)==1: text=parts[0]
            else: raise ValueError('Use /bot controls for the expected format.')
            if not text or len(text)>200 or (kind=='holiday' and len(url)>60): raise ValueError('Use a short printable message.')
            with self.db:
                if self.db.execute('SELECT count(*) FROM bot_content').fetchone()[0]>=1000: raise ValueError('Library full. Remove an older entry first.')
                row=self.db.execute('INSERT INTO bot_content(kind,topic,text,url,day) VALUES (?,?,?,?,?)',(kind,topic,clean(text,200),url,day))
            return [f'Saved #{row.lastrowid}.']
        if op in ('remove','sourceon','sourceoff','sourceremove'):
            if not value.isdecimal(): raise ValueError('Supply an entry ID.')
            with self.db:
                if op=='remove': count=self.db.execute('DELETE FROM bot_content WHERE id=?',(int(value),)).rowcount
                elif op=='sourceremove':
                    count=self.db.execute('DELETE FROM bot_source WHERE id=?',(int(value),)).rowcount
                    self.db.execute('DELETE FROM bot_headline WHERE source=?',(int(value),))
                else: count=self.db.execute('UPDATE bot_source SET enabled=? WHERE id=?',(int(op=='sourceon'),int(value))).rowcount
            return ['Saved.' if count else 'Entry not found.']
        if op=='sourceadd':
            public_https(value)
            with self.db:
                if self.db.execute('SELECT count(*) FROM bot_source').fetchone()[0]>=12: raise ValueError('Maximum 12 feeds.')
                self.db.execute('INSERT OR IGNORE INTO bot_source(url) VALUES (?)',(value,))
            self.next_feed=0;return ['Feed saved. It will be checked in the background.']
        if op=='refresh':
            if self.clock()<self.next_feed-1500: raise ValueError('Wait five minutes between feed refreshes.')
            self.next_feed=0;return ['Feed refresh queued.']
        if op=='clearlearning':
            with self.db:self.db.execute('DELETE FROM bot_interest')
            return ['Aggregate learning cleared.']
        if op in ('say','brief'):
            room,_,message=value.partition(' ');room=room.lstrip('#')
            if op=='brief':message=self.news()
            if not self.say(room,message,force=True): raise ValueError('That room is unavailable or has no active callers.')
            return ['Posted.']
        raise ValueError('Unknown control. Type /bot controls.')

    def admin(self, command, target):
        if command=='bot-master':
            op,_,account=target.partition(' ')
            if op=='list':return '\n'.join(row[0] for row in self.db.execute('SELECT caller FROM bot_master')) or 'No bot masters.'
            if op not in ('add','remove') or not re.fullmatch(r'[a-z0-9-]{1,20}/[a-z0-9_-]{1,24}',account):return 'Use bot-master add|remove BOARD/ID.'
            if op=='add' and not self.db.execute('SELECT 1 FROM caller_profile WHERE id=?',(account,)).fetchone():return 'Known caller identity required.'
            with self.db:
                if op=='add':self.db.execute('INSERT OR IGNORE INTO bot_master VALUES (?)',(account,))
                else:self.db.execute('DELETE FROM bot_master WHERE caller=?',(account,))
            self.hub.room_info();return 'Bot master updated.'
        op,_,value=target.partition(' ')
        if op=='status': return '\n'.join(self.status())
        try:return '\n'.join(self.change(op,value))
        except (ValueError,TypeError) as error:return str(error)

    async def refresh(self):
        rows=self.db.execute('SELECT id,url FROM bot_source WHERE enabled=1 LIMIT 12').fetchall()
        for source,url in rows:
            try:
                headlines=await asyncio.wait_for(asyncio.to_thread(fetch_feed,url),20)
                result=f'{len(headlines)} dated headlines'
            except Exception as error:
                headlines=None;result='Unavailable ('+type(error).__name__+')'
            if self.db.execute('SELECT 1 FROM bot_source WHERE id=? AND url=? AND enabled=1',(source,url)).fetchone() is None: continue
            with self.db:
                self.db.execute('UPDATE bot_source SET last_check=?,result=? WHERE id=?',(self.today().isoformat(),result,source))
                if headlines is not None:
                    self.db.execute('DELETE FROM bot_headline WHERE source=?',(source,))
                    self.db.executemany('INSERT OR IGNORE INTO bot_headline VALUES (?,?,?,?)',((source,*item) for item in headlines))

    def tick(self):
        if self.setting('enabled') != '1':return
        now=self.clock()
        if now >= self.next_feed and (self.feed_task is None or self.feed_task.done()):
            self.next_feed=now+1800;self.feed_task=asyncio.create_task(self.refresh())
        if self.setting('auto')!='1':return
        interval=int(self.setting('interval'))*60
        for room in self.setting('rooms').split(','):
            humans=self.humans(room)
            if not self.active(room) or self.quiet(room) or not 0<len(humans)<=int(self.setting('crowd')):continue
            if room not in self.last_activity:self.last_activity[room]=now
            if now-max(self.last_activity[room],self.last_post.get(room,0)) < interval:continue
            choices=['topic','topic','joke','site','bbs','news','holiday']
            kind=self.choose("idle:"+room,choices)
            self.say(room,self.feature(kind,room))

    async def close(self):
        if self.feed_task and not self.feed_task.done():
            self.feed_task.cancel();await asyncio.gather(self.feed_task,return_exceptions=True)
