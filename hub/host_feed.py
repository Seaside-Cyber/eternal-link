"""Fetch dated public RSS/Atom headlines for the host; never fetch caller URLs."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import ipaddress
import re
import socket
import ssl
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

MAX_BYTES = 512 * 1024


def public_https(url):
    if not isinstance(url, str) or len(url) > 240 or any(ord(c) < 33 or ord(c) > 126 for c in url):
        raise ValueError('Use a public HTTPS URL.')
    p = urlsplit(url)
    if (p.scheme != 'https' or not p.hostname or p.username or p.password or p.fragment
            or p.port not in (None, 443) or not re.fullmatch(r'[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+', p.hostname)):
        raise ValueError('Use a public HTTPS URL without credentials, fragments or a custom port.')
    return p


def clean(value, limit=140):
    return ' '.join(re.sub(r'[^ -~]', ' ', value or '').split())[:limit]


def rss_items(data):
    if re.search(br'<!\s*(DOCTYPE|ENTITY)', data, re.I):
        raise ValueError('Unsupported feed declaration.')
    root = ET.fromstring(data)
    for entry in root.findall('.//item')[:20] + root.findall('.//{http://www.w3.org/2005/Atom}entry')[:20]:
        def field(name):
            return entry.findtext(name) or entry.findtext('{http://www.w3.org/2005/Atom}'+name)
        title = clean(field('title'))
        link = field('link')
        if not link:
            element = entry.find('{http://www.w3.org/2005/Atom}link')
            link = element.get('href') if element is not None else ''
        raw = field('pubDate') or field('published') or field('updated') or ''
        try:
            public_https(link)
            try:
                stamp = parsedate_to_datetime(raw)
            except (ValueError, TypeError):
                stamp = datetime.fromisoformat(raw.replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                continue
            day = stamp.astimezone(timezone.utc).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            continue
        if title:
            yield (day, title, link)


def fetch_feed(url):
    p = public_https(url)
    # Resolve once, reject private and special-use addresses, and connect to the
    # vetted address while retaining the original TLS SNI/certificate hostname.
    infos = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
    addresses = list(dict.fromkeys(info[4][0] for info in infos))
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise ValueError('Feed host must resolve only to public IP addresses.')
    conn = http.client.HTTPSConnection(p.hostname, 443, timeout=8, context=ssl.create_default_context())
    conn._create_connection = lambda _address, timeout, source_address: socket.create_connection((addresses[0], 443), timeout, source_address)
    try:
        conn.request('GET', (p.path or '/') + ('?' + p.query if p.query else ''), headers={'User-Agent':'Eternal-Link-Dialtone/1.0', 'Accept':'application/rss+xml, application/atom+xml, application/xml, text/xml', 'Accept-Encoding':'identity'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('Feed did not return HTTP 200.')
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Feed is too large.')
        return list(rss_items(data))
    finally:
        conn.close()
