"""Dialtone: hub-owned, public-room community host and channel service."""
import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import random
import re
import time

import host_content as content
from host_ai import Mentor, MAX_DAILY
from urllib.parse import urlsplit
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
NEWS_CATEGORIES = ('world','science','technology','culture','sports','scene')
WORLD_FEEDS = (
    ('world','https://feeds.bbci.co.uk/news/world/rss.xml'),
    ('world','https://www.pbs.org/newshour/feeds/rss/headlines'),
    ('world','https://news.un.org/feed/subscribe/en/news/all/rss.xml'),
    ('science','https://www.nasa.gov/feed/'),
    ('science','https://feeds.bbci.co.uk/news/science_and_environment/rss.xml'),
    ('technology','https://feeds.bbci.co.uk/news/technology/rss.xml'),
    ('sports','https://feeds.bbci.co.uk/sport/rss.xml'),
    ('culture','https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml'),
)
DEFAULTS = {'enabled': '0', 'auto': '1', 'greet': '1', 'interval': '10', 'crowd': '3', 'rooms': ','.join(ROOMS), 'ai':'0', 'ai_daily':str(MAX_DAILY)}
COMMANDS = {'!bot', '!joke', '!topic', '!news', '!events', '!bbs', '!site', '!holiday', '!art'}


class Dialtone:
    def __init__(self, hub, clock=time.monotonic, today=lambda: datetime.now(ZoneInfo("America/New_York")).date()):
        self.hub, self.db, self.clock, self.today = hub, hub.stats, clock, today
        self.last_activity, self.last_post, self.last_greet, self.last_reply = {}, {}, {}, {}
        self.last_choice = {}
        self.last_idle_prompt = {}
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
        if 'category' not in {row[1] for row in self.db.execute('PRAGMA table_info(bot_source)')}:
            self.db.execute("ALTER TABLE bot_source ADD COLUMN category TEXT NOT NULL DEFAULT 'scene'")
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
            if not self.db.execute("SELECT 1 FROM bot_settings WHERE key='participant_voice'").fetchone():
                if not fresh:
                    for (_, dj), welcome in zip(content.GREETING_UPDATES,content.PARTICIPANT_GREETINGS):
                        self.db.execute("UPDATE bot_content SET text=? WHERE kind='greeting' AND topic='' AND url='' AND day='' AND text=?",(welcome,dj))
                for room,prompts in content.GENERAL_TOPICS.items():
                    for prompt in prompts:
                        if not self.db.execute("SELECT 1 FROM bot_content WHERE kind='topic' AND topic=? AND text=?",(room,prompt)).fetchone():
                            self.db.execute("INSERT INTO bot_content(kind,topic,text) VALUES ('topic',?,?)",(room,prompt))
                for category,url in WORLD_FEEDS:
                    if self.db.execute("SELECT 1 FROM bot_source WHERE url=?",(url,)).fetchone():
                        self.db.execute("UPDATE bot_source SET category=? WHERE url=? AND category='scene'",(category,url))
                    elif self.db.execute("SELECT count(*) FROM bot_source").fetchone()[0]<12:
                        self.db.execute("INSERT INTO bot_source(url,category) VALUES (?,?)",(url,category))
                self.db.execute("INSERT INTO bot_settings VALUES ('participant_voice','1')")
        self.mentor = Mentor(self)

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

    def topic(self, room):
        if room == 'lobby' and random.random() < .2:
            ranked = self.db.execute('SELECT topic,score FROM bot_interest ORDER BY score DESC LIMIT 3').fetchall()
            if ranked:
                room = random.choices([r[0] for r in ranked], weights=[min(r[1], 50) for r in ranked])[0]
        pick = self.choose('topic:'+room, self.items('topic', room) or self.items('topic','lobby'))
        prompt = pick[0] if pick else 'What is everyone working on today?'
        return prompt

    def news_items(self, category='all'):
        today=self.today()
        last=today.isoformat()
        items=[]
        for day,title,url,kind in self.db.execute("SELECT day,text,url,topic FROM bot_content WHERE kind='news' AND day<=?",(last,)):
            items.append((day,title,url,kind if kind in NEWS_CATEGORIES else 'scene'))
        items.extend(self.db.execute('SELECT h.day,h.title,h.url,s.category FROM bot_headline h JOIN bot_source s ON s.id=h.source WHERE s.enabled=1 AND h.day<=?',(last,)).fetchall())
        return sorted({item for item in items if (category=='all' or item[3]==category)
                       and item[0]>=(today-timedelta(days=45 if item[3]=='scene' else 7)).isoformat()},reverse=True)

    def news(self, category='all'):
        category=category.strip().lower() or 'all'
        if category not in ('all',*NEWS_CATEGORIES):
            return 'Choose !news world, science, technology, culture, sports, scene, or all.'
        items=self.news_items(category)
        if not items:
            return 'I have no recent verified headlines in that category right now. Try another category with !news.'
        if category=='all':
            available=[kind for kind in NEWS_CATEGORIES if any(row[3]==kind for row in items)]
            kind=self.choose('news-category',available)
            items=[row for row in items if row[3]==kind]
        day,title,url,kind=self.choose('news:'+category,items[:12])
        label='Scene brief' if kind=='scene' else kind.title()+' news'
        source=urlsplit(url).hostname or 'source'
        prefix=f'{label} ({day}, {source}): '
        if len(prefix)+len(url)+13>280: prefix=f'{label} ({day}): '
        space=280-len(prefix)-3-len(url)
        if space<5:return f'{label} ({day}) | {url}'
        if len(title)>space: title=title[:max(1,space-3)].rstrip()+'...'
        return f'{prefix}{title} | {url}'

    def news_context(self, text):
        # Give the model verified titles only for relevant current-affairs queries.
        if not re.search(r'\b(news|today|current|recent|latest|happening|world|election|event|headline|war|sports)\b',text,re.I):return ''
        words={w for w in re.findall(r'[a-z0-9]{4,}',text.lower()) if w not in {'what','news','today','world','about','current','latest','tell','happening','this','that','recent'}}
        items=self.news_items('all')
        ranking=sorted(items,key=lambda row:(len(words & set(re.findall(r'[a-z0-9]{4,}',row[1].lower()))),row[0]),reverse=True)
        lines=[f'{day}, {urlsplit(url).hostname}: {title}' for day,title,url,_ in ranking[:3]]
        return ' | '.join(lines)[:650]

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
            return 'Nothing on my holiday calendar in the next two weeks. Any local traditions to share?'
        event, name, cheer = min(upcoming)
        return cheer if event == now else f'{name} is coming up on {event:%b %d}. Any holiday plans or traditions?'

    def response(self, caller, question):
        lower = question.casefold()
        if re.search(r'\b(joke|funny|laugh)\b',lower): return self.feature('joke',caller.room)
        if re.search(r'\b(news|headlines?|current events|world events)\b',lower):
            category=next((kind for kind in NEWS_CATEGORIES if re.search(r'\b'+kind+r'\b',lower)), 'all')
            return self.news(category)
        if re.search(r'\b(holiday|christmas|thanksgiving|halloween|new year)\b',lower): return self.holiday()
        if caller.room == 'help':
            for pattern, reply in content.HELP_RESPONSES:
                if re.search(pattern,lower): return reply
            return 'Tell me the program, operating system, and exact error. Leave out passwords and keys. I can suggest basic checks, or a sysop may be able to help.'
        for pattern, replies in content.CONVERSATION:
            if re.search(pattern, lower): return self.choose('reply:'+pattern,list(replies))
        return self.choose('conversation', [
            'Tell me a little more about that. What part interests you most?',
            'I can see why that might be interesting. What would you like to explore?',
            'That is worth talking about. What is your take on it?',
            'I would like to hear more about that.',
        ])

    def feature(self, kind, room, arg=''):
        if kind == 'topic': return self.topic(room)
        if kind in ('news','events'): return self.news(arg or ('world' if kind=='events' else 'all'))
        if kind == 'holiday': return self.holiday()
        if kind in {'joke','site','bbs'}:
            item = self.choose(kind, self.items(kind))
            if not item: return 'Nothing in that part of the library yet.'
            message = item[0] + (' | '+item[1] if item[1] else '')
            return message
        return 'I am Dialtone, your automated chat companion. Ask me about any topic with @Dialtone. Try !news world, !events, !topic, !joke, !bbs, !site or !holiday.'

    def entry(self, caller, room):
        if not self.active(room) or self.quiet(room) or caller.id.startswith('eternal-irc/'):
            return
        now = self.clock()
        self.last_activity[room] = now
        caller.send('Dialtone [BOT] is here. Ask @Dialtone about any subject, or type !bot. Addressed questions may use a hosted model; omit private details.')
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
        if addressed:
            if self.answer_allowed(caller):self.respond(caller,addressed[1])
        elif len(self.humans(room)) == 1 and ('?' in text or re.search(r'\b(hi|hey|hello|howdy|yo|good morning|good evening|anyone here|lonely)\b',text,re.I)) and self.answer_allowed(caller):
            self.say(room,self.response(caller,text))

    def respond(self, caller, question):
        lower=question.casefold()
        if re.search(r'\b(joke|news|headlines?|current events|world events|holiday|christmas|thanksgiving|halloween|new year)\b',lower) and not re.search(r'\b(why|explain|think|opinion|meaning)\b',lower):
            self.say(caller.room,self.response(caller,question));return
        # Keep exact Eternal Link help directions grounded in the existing local guide.
        if caller.room=='help' and re.search(r'\b(eternal link|door.sys|mystic setup|bbs key|link my bbs|install.*door|web code)\b',lower):
            self.say(caller.room,self.response(caller,question));return
        if not self.mentor.request(caller,question):self.say(caller.room,self.response(caller,question))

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
                if self.answer_allowed(caller): self.respond(caller,value)
                return True
            if not self.master(caller):
                caller.send('Only a designated Dialtone bot master may use those controls.');return True
            self.manage(caller,op,value);return True
        if cmd in COMMANDS or cmd == '/art':
            if cmd in ('!art','/art'):
                if self.active(caller.room): self.art(caller,arg)
                else: caller.send('Dialtone is unavailable in this room.')
            elif not self.active(caller.room): caller.send('Dialtone is unavailable in this room.')
            elif self.answer_allowed(caller): self.say(caller.room,self.feature(cmd[1:],caller.room,arg))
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
        return [f'Dialtone | {settings}', 'Library: '+counts, 'Bot masters: '+', '.join(row[0] for row in self.db.execute('SELECT caller FROM bot_master ORDER BY caller')), self.mentor.status()]

    def manage(self, caller, op, value):
        if op == 'controls':
            for line in ('/bot status | /bot on | /bot off | /bot auto on|off | /bot greet on|off',
                         '/bot interval MINUTES | /bot crowd COUNT | /bot rooms lobby,retro,...',
                         '/bot ai on|off | /bot aidaily 1-100 | !news world|science|technology|culture|sports|scene',
                         '/bot list KIND [PAGE] | /bot add KIND TEXT | /bot remove ID',
                         'Kinds: greeting, joke, topic, site, bbs, news, holiday, sources, learning',
                         'topic: ROOM | TEXT; site: TEXT | HTTPS_URL; news: [CATEGORY |] YYYY-MM-DD | HEADLINE | HTTPS_URL',
                         'holiday: MM-DD | NAME | GREETING; greeting may include {name}',
                         '/bot sourceadd [CATEGORY] HTTPS_FEED | /bot sourcecategory ID CATEGORY',
                         '/bot sourceon ID | /bot sourceoff ID | /bot sourceremove ID',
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
        if op=='aidaily':
            if not value.isdecimal() or not 1<=int(value)<=MAX_DAILY: raise ValueError('Choose 1-100 requests per UTC day.')
            self.set('ai_daily',value);return ['Model replies per UTC day: '+value]
        if op=='ai' and value=='on' and not self.mentor.provider:raise ValueError('Hosted model has not been configured by the server operator.')
        if op in ('greet','auto','ai') and value in ('on','off'):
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
            if kind=='sources': rows=self.db.execute('SELECT id,category,url,enabled,last_check,result FROM bot_source ORDER BY id LIMIT 10 OFFSET ?', (offset,)).fetchall()
            elif kind=='learning': rows=self.db.execute('SELECT topic,score FROM bot_interest ORDER BY score DESC').fetchall()
            else: rows=self.db.execute('SELECT id,topic,day,text,url FROM bot_content WHERE kind=? ORDER BY id LIMIT 10 OFFSET ?', (kind,offset)).fetchall()
            return [' | '.join(str(v) for v in row if v!='') for row in rows] or ['No entries.']
        if op=='add':
            kind,_,raw=value.partition(' ');parts=[part.strip() for part in raw.split('|')];topic=url=day=''
            if kind=='topic' and len(parts)==2 and parts[0] in ROOMS: topic,text=parts
            elif kind=='news' and len(parts) in (3,4):
                if len(parts)==4: topic,day,text,url=parts
                else: day,text,url=parts
                if topic and topic not in NEWS_CATEGORIES:raise ValueError('Choose a supported news category.')
                day=date.fromisoformat(day).isoformat();public_https(url)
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
        if op=='sourcecategory':
            source,_,category=value.partition(' ')
            if not source.isdecimal() or category not in NEWS_CATEGORIES:raise ValueError('Use source ID and category: '+', '.join(NEWS_CATEGORIES))
            with self.db: count=self.db.execute('UPDATE bot_source SET category=? WHERE id=?',(category,int(source))).rowcount
            return ['Saved.' if count else 'Entry not found.']
        if op=='sourceadd':
            category='scene'
            if ' ' in value: category,value=value.split(' ',1)
            if category not in NEWS_CATEGORIES:raise ValueError('Choose a supported news category.')
            public_https(value)
            with self.db:
                if self.db.execute('SELECT count(*) FROM bot_source').fetchone()[0]>=12: raise ValueError('Maximum 12 feeds.')
                self.db.execute('INSERT OR IGNORE INTO bot_source(url,category) VALUES (?,?)',(value,category))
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
            if self.last_idle_prompt.get(room,-1e9)>=self.last_activity[room]:continue
            choices=['topic','topic','topic','news','news','holiday','joke'] if room in ('lobby','off-topic') else ['topic','topic','news','joke','site']
            kind=self.choose("idle:"+room,choices)
            if self.say(room,self.feature(kind,room)):self.last_idle_prompt[room]=now

    async def close(self):
        await self.mentor.close()
        if self.feed_task and not self.feed_task.done():
            self.feed_task.cancel();await asyncio.gather(self.feed_task,return_exceptions=True)
