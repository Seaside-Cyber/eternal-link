"""Explicitly addressed, bounded hosted Dialtone replies. No persistent chat history."""
from dataclasses import dataclass
from datetime import datetime, timezone
from collections import deque
import asyncio
import json
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

CONFIG = Path('/etc/eternal-link/dialtone-ai.json')
MAX_DAILY = 100


@dataclass(frozen=True)
class Provider:
    endpoint: str
    token: str

    @classmethod
    def load(cls, path=CONFIG):
        try:
            path = Path(path)
            if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_mode & 0o077:
                return None
            data = json.loads(path.read_text(encoding='utf-8'))
            endpoint, token = data['endpoint'], data['token']
            parsed = urlsplit(endpoint)
            if (parsed.scheme != 'https' or not parsed.hostname or not parsed.hostname.endswith('.workers.dev')
                    or parsed.username or parsed.password or parsed.port not in (None,443)
                    or parsed.path != '/reply' or parsed.query or parsed.fragment or not re.fullmatch('[a-f0-9]{64}',token)):
                return None
            return cls(endpoint, token)
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def reply(self, text, history, news):
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, *_args, **_kw):
                return None
        payload = json.dumps({'text': text, 'history': history, 'news': news}).encode('ascii')
        request = Request(self.endpoint, data=payload, headers={'Authorization':'Bearer '+self.token,
                          'Content-Type':'application/json','User-Agent':'Eternal-Link-Dialtone/2.0'})
        with build_opener(NoRedirect()).open(request, timeout=14) as response:
            raw = response.read(8193)
        if len(raw)>8192:
            raise ValueError('Response too large')
        data = json.loads(raw)
        return data['text'] if isinstance(data.get('text'),str) else ''


# Never attach caller identity, board names, IPs, emails, URLs, passwords or other
# obvious identifiers to the model request. Callers are also told to omit details.
SENSITIVE = re.compile(r'\b(?:my|our)\s+(?:full name|real name|home address|street address|phone number|social security number|password|api key|credit card|private key|email address)\b|\b(?:password|secret|token|api[ _-]?key)\s*[:=]',re.I)
IDENTIFIERS = (
    r'https?://[^\s]+|www\.[^\s]+',
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    r'\b(?:\d{1,3}\.){3}\d{1,3}\b',
    r'(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])',
    r'(?<!\w)\+?\d[\d(). -]{7,}\d(?!\w)',
    r'\b\d+\s+[A-Za-z0-9 .-]{2,40}\s+(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|court|ct|boulevard|blvd)\b',
    r'(?<!\w)@[A-Za-z0-9_-]+(?:@[A-Za-z0-9_.-]+)?',
    r'\b[0-9a-f]{24,}\b',
)


def redact(text, identities=()):
    if not isinstance(text,str) or SENSITIVE.search(text):
        return ''
    for identity in sorted(set(identities),key=len,reverse=True):
        if len(identity)>=3:
            text = re.sub(r'(?<![\w])'+re.escape(identity)+r'(?![\w])','[caller]',text,flags=re.I)
    for pattern in IDENTIFIERS:
        text = re.sub(pattern,'[redacted]',text,flags=re.I)
    return ' '.join(re.sub(r'[^ -~]',' ',text).split())[:300]


def clean_reply(text):
    if not isinstance(text,str):return ''
    text = ' '.join(re.sub(r'[^ -~]',' ',text).split()).strip()
    # Raw markup and URLs are reserved for the hub's verified built-in features.
    text = re.sub(r'https?://\S+|www\.\S+', '', text)
    text = re.sub(r'\{[a-z]+\}|:[a-z]+:', '',text,flags=re.I).strip()
    if len(text)<=280:return text
    cut=text[:280]
    end=max(cut.rfind('. '),cut.rfind('? '),cut.rfind('! '))
    if end>=130:return cut[:end+1]
    return cut[:cut.rfind(' ')].rstrip(' ,;:')+'.' if ' ' in cut else cut


class Mentor:
    def __init__(self, bot, provider=None):
        self.bot, self.db = bot, bot.db
        self.provider = provider if provider is not None else Provider.load()
        self.history = {}  # short redacted exchanges for one caller/room, in memory only
        self.tasks = {}
        self.last_request = {}
        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS bot_ai_usage(day TEXT PRIMARY KEY, requests INTEGER NOT NULL)')

    @staticmethod
    def day():return datetime.now(timezone.utc).date().isoformat()

    def used(self):
        row=self.db.execute('SELECT requests FROM bot_ai_usage WHERE day=?',(self.day(),)).fetchone()
        return row[0] if row else 0

    def status(self):
        return f'Hosted mentor: {"configured" if self.provider else "not configured"}; {self.used()}/{self.bot.setting("ai_daily")} requests today (UTC)'

    def identities(self):
        values=[]
        for peer in self.bot.hub.online.values():
            values.extend((peer.id,peer.name,peer.name.rsplit('@',1)[0],peer.id.split('/',1)[0]))
        return values

    def request(self, caller, question):
        if self.bot.setting('ai')!='1' or not self.provider:return False
        room=caller.room;now=self.bot.clock();key=(caller.id,room)
        text=redact(question,self.identities())
        if not text:
            caller.send('Dialtone: keep private information out of requests. Ask in general terms.');return True
        self.history = {k:v for k,v in self.history.items() if now-v[0]<600}
        self.last_request={k:v for k,v in self.last_request.items() if now-v<60}
        if caller.id in self.tasks or len(self.tasks)>=2 or now-self.last_request.get(caller.id,-1e9)<12:
            caller.send('Dialtone: give me a moment to finish the conversation.');return True
        with self.db:
            day=self.day()
            if self.used()>=min(MAX_DAILY,int(self.bot.setting('ai_daily'))):return False
            self.db.execute('DELETE FROM bot_ai_usage WHERE day<?',(day,))
            self.db.execute('INSERT INTO bot_ai_usage VALUES (?,1) ON CONFLICT(day) DO UPDATE SET requests=requests+1',(day,))
        self.last_request[caller.id]=now
        history=list(self.history.get(key,(0,()))[1])[-4:]
        news=self.bot.news_context(text)
        task=asyncio.create_task(self.complete(caller,room,text,history,news))
        self.tasks[caller.id]=task
        task.add_done_callback(lambda done:self.tasks.pop(caller.id,None))
        return True

    async def complete(self, caller, room, text, history, news):
        try:
            reply=await asyncio.wait_for(asyncio.to_thread(self.provider.reply,text,history,news),16)
            reply=clean_reply(reply)
        except (OSError,ValueError,TypeError,KeyError,asyncio.TimeoutError):
            reply=''
        if (self.bot.setting('ai')!='1' or self.bot.hub.online.get(caller.id) is not caller or caller.room!=room
                or not self.bot.active(room) or self.bot.quiet(room)):
            return
        if reply:
            key=(caller.id,room)
            messages=history+[{'role':'user','content':text[:280]},{'role':'assistant','content':redact(reply,self.identities())[:280]}]
            self.history[key]=(self.bot.clock(),deque(messages[-4:],maxlen=4))
            self.bot.say(room,reply)
        else:
            self.bot.say(room,self.bot.response(caller,text))

    async def close(self):
        tasks=list(self.tasks.values())
        for task in tasks:task.cancel()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
        self.history.clear()
