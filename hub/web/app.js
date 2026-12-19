'use strict';

const $ = id => document.getElementById(id);
const publicRooms = ['#lobby', '#retro', '#ansi', '#doors', '#majormud', '#help', '#off-topic', '#irc'];
const roomGuides = {
  '#lobby': ['Lobby', 'The first stop for callers from the web and the boards.',
    'Say hi, ask a question, or hang out and see where the conversation goes.', 'Say hello', 'Hey, everyone! What BBS are you calling from?'],
  '#retro': ['Retro Computing', 'Old computers and the things we still use.',
    'What’s on the workbench? Ask about a machine or tell us about one you miss.', 'Ask about first computers', 'What was your first computer?'],
  '#ansi': ['ANSI Art', 'Text-mode art and artpacks.',
    'Explore the shared gallery with !art list, then type !art followed by a work ID.', 'Ask about ANSI art', 'What ANSI artist or art pack should I check out?'],
  '#doors': ['Door Games', 'The games people still call in to play.',
    'Compare notes, find a game to try, or see who’s up for a round.', 'Ask what people play', 'What BBS game are you playing lately?'],
  '#majormud': ['MajorMUD', 'Find a party, compare builds, or ask about a quest.',
    'Looking for a group? Share your board, class, level, and where you want to hunt.', 'Start a party check',
    'Anyone up for a MajorMUD party? What board are you on, and what class and level are you playing?'],
  '#help': ['Help Desk', 'Get help with chatting, calling a BBS, or linking a board.',
    'Ask @Dialtone a basic troubleshooting question or tell us what you are trying to do.', 'Ask for help',
    'Could someone give me a hand with '],
  '#off-topic': ['Off Topic', 'A room for whatever else is on your mind.',
    'Working on something interesting? Tell us about it.', 'Start a conversation',
    'What has everyone been working on lately?'],
  '#irc': ['IRC Relay', 'The shared room with #eternallink on IRC.']
};
const boardLabels = {
  'eternal-bbs': 'Eternal BBS', 'eternal-underground': 'Eternal Underground',
  'web-guest': 'Web guest', 'eternal-irc': 'IRC relay', 'eternal-link-bot': 'Channel services'
};
const roomPattern = /^#[a-z0-9-]{1,24}$/;
const accountPattern = /^[a-z0-9-]{1,20}\/[a-z0-9_-]{1,24}$/;
const messageColors = ['red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white'];
const symbols = {heart:'♥', smile:'☺', star:'★', music:'♪', check:'✓', block:'█', shade:'▒', spark:'∙'};
const conversationStart = $('conversation-start');
const dismissedStarters = new Set();
const starterStorageKey = 'eternal-link.dismissed-starters';
try {
  const saved = JSON.parse(localStorage.getItem(starterStorageKey) || '[]');
  if (Array.isArray(saved)) {
    for (const room of saved) {
      if (Object.hasOwn(roomGuides, room)) dismissedStarters.add(room);
    }
  }
} catch {
  // The control also works for this tab when browser storage is unavailable.
}
const narrow = matchMedia('(max-width: 680px)');
const compact = matchMedia('(max-width: 990px)');
const state = {
  live: false, csrf: '', generation: 0, room: '#lobby', view: '#lobby',
  joined: new Set(), rooms: new Map(), peers: new Map(), logs: new Map(), unread: new Map(),
  drafts: new Map(), own: null, pendingMenu: '', mobileChannels: false, people: !compact.matches
};

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}
function button(label, action, className) {
  const element = node('button', label, className);
  element.type = 'button';
  element.addEventListener('click', action);
  return element;
}
function splitName(qualified) {
  const at = qualified.lastIndexOf('@');
  return at < 0 ? [qualified, ''] : [qualified.slice(0, at), qualified.slice(at + 1)];
}
function boardLabel(board) {
  return Object.hasOwn(boardLabels, board) ? boardLabels[board] : board;
}
function formatMessage() {
  const draft = $('message');
  const start = draft.selectionStart, end = draft.selectionEnd;
  const selected = draft.value.slice(start, end);
  function insert(replacement, caret) {
    if (draft.value.length - selected.length + replacement.length > draft.maxLength) {
      closePanel();
      notice('There is not enough room in this message for that formatting.');
      draft.focus();
      return;
    }
    draft.setRangeText(replacement, start, end, 'end');
    closePanel();
    draft.focus();
    if (caret !== undefined) draft.setSelectionRange(start + caret, start + caret);
  }
  const palette = node('div', undefined, 'format-palette');
  const icons = node('div', undefined, 'format-palette');
  for (const color of messageColors) {
    const tag = '{' + color + '}';
    palette.append(button(color[0].toUpperCase() + color.slice(1), () =>
      insert(tag + selected + '{reset}', selected ? undefined : tag.length), 'color-' + color));
  }
  for (const [symbol, glyph] of Object.entries(symbols)) {
    const item = button(glyph, () => insert(':' + symbol + ':'));
    item.title = symbol;
    item.setAttribute('aria-label', 'Insert ' + symbol);
    icons.append(item);
  }
  showPanel('Color and symbols', [
    node('p', 'Select text to color it, or pick a color and start typing.'),
    palette, icons, node('p', 'BBS shortcuts: {cyan}Hello{reset} and :smile:.')
  ]);
}
function boardIdentity(board, platform, displayName) {
  const label = node('small', undefined, 'board-identity');
  const kind = (platform || '').toLowerCase();
  const software = board === 'web-guest' ? ['WEB', 'Browser guest']
    : board === 'eternal-irc' ? ['IRC', 'IRC relay']
    : board === 'eternal-link-bot' ? ['BOT', 'Automated channel host']
    : kind.includes('synchronet') ? ['SB', 'Synchronet']
    : kind.includes('mystic') ? ['MY', 'Mystic']
    : kind.includes('majorbbs') || kind.includes('worldgroup') ? ['MB', platform]
    : kind.includes('enigma') ? ['EN', platform]
    : ['BBS', platform || 'BBS software unlisted'];
  const mark = node('span', software[0], 'platform-mark');
  mark.title = software[1];
  mark.setAttribute('aria-label', software[1]);
  label.append(mark, document.createTextNode(displayName || boardLabel(board)));
  return label;
}
function avatar(name, pink = false) {
  const initials = name.trim().split(/\s+/).slice(0, 2).map(s => s[0] || '').join('').toUpperCase();
  const element = node('span', initials || '·', pink ? 'avatar pink' : 'avatar');
  element.setAttribute('aria-hidden', 'true');
  return element;
}
function styled(element, value) {
  const pattern = /\{\{|\{(red|green|yellow|blue|magenta|cyan|white|reset)\}|:(heart|smile|star|music|check|block|shade|spark):/g;
  let color = '', cursor = 0;
  function add(text) {
    if (!text) return;
    if (color) element.append(node('span', text, 'color-' + color));
    else element.append(document.createTextNode(text));
  }
  for (const match of value.matchAll(pattern)) {
    add(value.slice(cursor, match.index));
    if (match[0] === '{{') add('{');
    else if (match[1]) color = match[1] === 'reset' ? '' : match[1];
    else add(symbols[match[2]]);
    cursor = match.index + match[0].length;
  }
  add(value.slice(cursor));
}
function drawMessage(event) {
  if (event.type === 'art') {
    const frame = node('figure', undefined, 'gallery-piece');
    const imageLink = document.createElement('a'); imageLink.href = event.image; imageLink.target = '_blank'; imageLink.rel = 'noopener noreferrer';
    const img = document.createElement('img'); img.src = event.image; img.alt = event.title; img.loading = 'lazy'; imageLink.append(img);
    const caption = node('figcaption', event.title + ' · '); const source = node('a','Original artpack'); source.href = event.source; source.target = '_blank'; source.rel = 'noopener noreferrer'; caption.append(source);
    frame.append(imageLink,caption); return frame;
  }
  if (!event.name) {
    const element = node('p', undefined, 'activity ' + (event.type || ''));
    const movement = /^\* (.+@[a-z0-9-]+) (joined #[a-z0-9-]+|left(?: #[a-z0-9-]+)?)\.$/.exec(event.text);
    if (movement) {
      const [handle, board] = splitName(movement[1]);
      element.className = 'activity movement';
      const direction = movement[2].startsWith('joined') ? 'entered' : 'left';
      element.append(node('span', direction === 'entered' ? '›' : '‹', 'movement-mark'),
        node('strong', handle), document.createTextNode(' · ' + boardLabel(board) + ' ' + direction + ' the room'));
    } else {
      styled(element, event.text);
    }
    return element;
  }
  const [handle, board] = splitName(event.name);
  const item = node('article', undefined, 'chat-row');
  item.classList.toggle('own-message', event.name === state.own?.name);
  const message = node('div');
  const timestamp = node('time', new Date(event.at).toLocaleTimeString([], {hour:'numeric', minute:'2-digit'}), 'time');
  timestamp.dateTime = new Date(event.at).toISOString();
  message.className = 'chat-text';
  message.append(node('strong', handle, 'sender'));
  if (board) message.append(node('span', boardLabel(board), 'board'));
  message.append(document.createTextNode(': '));
  styled(message, event.text);
  item.append(timestamp, message);
  return item;
}
function nearBottom() {
  const log = $('messages');
  return log.scrollHeight - log.scrollTop - log.clientHeight < 64;
}
function latest() {
  $('messages').scrollTop = $('messages').scrollHeight;
  $('jump').hidden = true;
}
function appendEvent(key, event) {
  const entries = state.logs.get(key) || [];
  const item = {...event, at: Date.now()};
  entries.push(item);
  if (entries.length > 220) entries.shift();
  state.logs.set(key, entries);
  if (key === state.view) {
    const follow = nearBottom();
    const log = $('messages');
    log.append(drawMessage(item));
    if (log.childElementCount > 221) conversationStart.nextElementSibling?.remove();
    if (follow) latest();
    else $('jump').hidden = false;
  } else if (event.name || event.type === 'action') {
    state.unread.set(key, (state.unread.get(key) || 0) + 1);
    drawNavigation();
  }
}
function navButton(key, label, sigil, action) {
  const element = button('', action, 'nav-entry');
  const active = key === state.view;
  element.classList.toggle('active', active);
  if (active) element.setAttribute('aria-current', 'true');
  element.append(node('span', sigil, 'sigil'), node('span', label, 'nav-name'));
  const unread = state.unread.get(key);
  if (unread) {
    const badge = node('span', String(Math.min(unread, 99)), 'badge');
    badge.setAttribute('aria-label', unread + ' unread messages');
    element.append(badge);
  }
  return element;
}
function drawNavigation() {
  const activeElement = document.activeElement;
  const focusKey = activeElement?.dataset?.navKey;
  const rooms = [...new Set([...publicRooms, ...state.joined])].filter(room => !state.own?.guest || room !== '#irc');
  $('channels').replaceChildren(...rooms.map(room => {
    const entry = navButton(room, roomGuides[room]?.[0] || room.slice(1), state.rooms.get(room)?.public === false ? '▣' : '#', () => {
      state.mobileChannels = false;
      drawPanels();
      if (room === state.room) setView(room);
      else send((state.joined.has(room) ? '/switch ' : '/join ') + room);
    });
    entry.dataset.navKey = room;
    return entry;
  }));
  $('conversations').replaceChildren(...[...state.peers].map(([key, name]) => {
    const entry = navButton(key, name, '↔', () => {
      state.mobileChannels = false;
      drawPanels();
      setView(key);
    });
    entry.dataset.navKey = key;
    return entry;
  }));
  if (focusKey && !document.activeElement.dataset.navKey) {
    [...document.querySelectorAll('[data-nav-key]')].find(item => item.dataset.navKey === focusKey)?.focus();
  }
}
function setView(key) {
  state.drafts.set(state.view, $('message').value);
  state.view = key;
  state.unread.delete(key);
  $('message').value = state.drafts.get(key) || '';
  $('messages').replaceChildren(conversationStart, ...(state.logs.get(key) || []).map(drawMessage));
  drawNavigation();
  drawRoom();
  latest();
}
function profile(member) {
  const [name] = splitName(member.name);
  const controls = [node('p', member.name + (member.platform ? ' · ' + member.platform : ''))];
  if (!state.own?.guest && member.board !== 'web-guest') {
    controls.push(button('Direct message', () => {
      if (!accountPattern.test(member.id)) return;
      const key = 'pm:' + member.id;
      state.peers.set(key, member.name);
      closePanel();
      setView(key);
      $('message').focus();
    }));
  }
  controls.push(button('Wave in this room', () => {closePanel();send('/wave ' + member.id);}));
  const board = member.board_controls;
  if (board && accountPattern.test(member.id)) {
    const moderate = (label, command, confirm = false) => controls.push(button(label, () => {
      if (confirm && !window.confirm(label + ' ' + name + '?')) return;
      closePanel();
      send(command + ' ' + member.id);
    }));
    if (board.assign) {
      if (board.moderator) moderate('Remove board moderator role', '/boardunmod');
      else moderate('Make board moderator', '/boardmod', true);
    }
    if (board.act) {
      if (board.muted) moderate('Unmute', '/boardunmute');
      else moderate('Mute', '/boardmute');
      moderate('Remove from chat', '/boardkick', true);
    }
  }
  showPanel(name, controls);
}
function drawRoom() {
  const pm = state.view.startsWith('pm:');
  const name = pm ? (state.peers.get(state.view) || 'Direct message') : state.view;
  const room = state.rooms.get(state.room);
  const guide = pm ? undefined : roomGuides[name];
  $('channel-title').textContent = name;
  $('topic').textContent = pm ? 'Direct message · session only'
    : room?.topic || guide?.[1] || '';
  $('privacy').textContent = pm ? 'Private message' : room?.public === false ? 'Invite-only room' : room?.irc_channel ? 'Relays to IRC ' + room.irc_channel : 'Public room';
  $('message').placeholder = pm ? 'Message ' + splitName(name)[0] : 'Message ' + name;
  conversationStart.hidden = !guide?.[2] || dismissedStarters.has(name);
  if (guide?.[2] && conversationStart.dataset.room !== name) {
    conversationStart.dataset.room = name;
    $('room-welcome').textContent = name === '#lobby' ? 'Welcome to the lobby' : guide[0];
    $('room-opening').textContent = guide[2];
    $('icebreaker').textContent = guide[3];
  }
  $('memo-card').hidden = !room?.memo;
  $('memo').replaceChildren();
  if (room?.memo) styled($('memo'), room.memo);
  const members = room?.members || [];
  $('count').value = room ? String(room.count) : '';
  const visibleCallers = members.filter(member => !member.service && member.board !== 'eternal-irc');
  const people = visibleCallers.concat(members.filter(member => member.service || member.board === 'eternal-irc'));
  const presenceNote = $('room-presence');
  const quiet = visibleCallers.every(member => member.id === state.own?.id || member.ghost || member.away);
  const more = room?.count > members.length;
  presenceNote.hidden = !room || (!quiet && !more);
  presenceNote.textContent = more ? 'Showing ' + members.length + ' of ' + room.count + ' in ' + state.room : 'Quiet right now. Stick around for the next caller.';
  const focused = $('roster').contains(document.activeElement) ? document.activeElement.dataset.member : '';
  $('roster').replaceChildren(...people.map(member => {
    const [handle, board] = splitName(member.name);
    const person = button('', () => member.service ? send('!bot') : profile(member), 'person');
    const details = node('span');
    const self = member.id === state.own?.id;
    const relay = member.board === 'eternal-irc';
    details.append(node('strong', self ? handle + ' (you)' : handle), boardIdentity(board || member.board, member.platform, member.board_name));
    const presence = node('span', undefined, 'presence' + (member.ghost ? ' ghost' : member.away ? ' away' : ''));
    presence.title = member.service ? 'Automated channel operator' : relay ? 'IRC relay' : member.ghost ? 'Parked' : member.away ? 'Away' : 'Online';
    person.classList.toggle('relay', relay);
    person.dataset.member = member.id;
    person.append(avatar(handle, /underground/i.test(board)), details, presence);
    person.disabled = Boolean(member.ghost || self);
    return person;
  }));
  if (focused) [...$('roster').children].find(person => person.dataset.member === focused)?.focus();
}
function drawPanels() {
  $('sidebar').hidden = narrow.matches && !state.mobileChannels;
  $('people').hidden = !state.people;
  $('lounge').classList.toggle('hide-roster', !state.people);
  $('mobile-channels').setAttribute('aria-expanded', String(state.mobileChannels));
  $('roster-toggle').setAttribute('aria-expanded', String(state.people));
}
function showPanel(title, content) {
  $('panel-title').textContent = title;
  $('panel-body').replaceChildren(...content);
  if (!$('panel').open) $('panel').showModal();
}
function closePanel() {if ($('panel').open) $('panel').close();}
function commandPanel(title, entries) {
  showPanel(title, entries.map(([label, command]) => button(label, () => {
    if (command === '/help') state.pendingMenu = 'Help';
    closePanel();
    send(command);
  })));
}
function formPanel(title, fields, label, onSubmit) {
  const form = node('form', undefined, 'panel-form');
  const values = {};
  for (const [key, text, max] of fields) {
    const input = document.createElement('input');
    const name = 'form-' + key;
    input.id = name;
    input.maxLength = max;
    input.required = true;
    const field = node('label', text);
    field.htmlFor = name;
    form.append(field, input);
    values[key] = input;
  }
  const submit = node('button', label, 'primary');
  const error = node('p');
  error.setAttribute('role', 'alert');
  form.append(submit, error);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const result = await onSubmit(Object.fromEntries(Object.entries(values).map(([key, input]) => [key, input.value.trim()])));
    if (typeof result === 'string') error.textContent = result;
    else if (result) closePanel();
  });
  showPanel(title, [form]);
}
function newRoom() {
  formPanel('Create an invite-only room', [['room', 'Room name · letters, numbers or hyphens', 24]], 'Create room', data => {
    if (!roomPattern.test('#' + data.room)) return 'Use 1–24 lowercase letters, numbers or hyphens.';
    return send('/create private ' + data.room);
  });
}
function invite() {
  formPanel('Invite a caller to ' + state.room, [['caller', 'Handle or board/account ID', 80]], 'Send invitation',
    data => send('/invite ' + data.caller));
}
function showMenu(event) {
  if (event.view === 'Rooms' && state.pendingMenu === 'Rooms') {
    state.pendingMenu = '';
    const entries = event.choices.filter(choice => /^\/join [a-z0-9-]{1,24}$/.test(choice.command));
    const controls = entries.map(choice => button(choice.label, () => {closePanel();send(choice.command);}));
    if (event.page > 1) controls.push(button('Previous page', () => directory(event.page - 1)));
    if (event.page < event.pages) controls.push(button('Next page', () => directory(event.page + 1)));
    if (!state.own?.guest) controls.push(button('Create an invite-only room', newRoom));
    showPanel('Browse rooms', controls);
  } else if (event.view === 'Help' && state.pendingMenu === 'Help') {
    state.pendingMenu = '';
    showPanel(event.title, event.lines.filter(Boolean).map(line => node('p', line)));
  }
}
function directory(page = 1) {
  state.pendingMenu = 'Rooms';
  send('/rooms ' + page);
}
function processUI(event) {
  if (event.type === 'identity') {
    state.own = event;
    const [handle, board] = splitName(event.name);
    $('handle').textContent = handle;
    $('board').replaceChildren(boardIdentity(board, event.platform, event.board_name));
    $('own-avatar').textContent = avatar(handle).textContent;
    $('games').hidden = Boolean(event.guest);
    $('dm-heading').hidden = Boolean(event.guest);
    drawNavigation();
  } else if (event.type === 'room' && roomPattern.test(event.room)) {
    state.rooms.set(event.room, event);
    if (event.room === state.room) drawRoom();
  } else if (event.type === 'art' && event.room === '#ansi' && state.joined.has(event.room) &&
    /^https:\/\/eternalbbs\.com\/assets\/gallery\/(acid-the-rock|ice-matrix|blocktronics-awe|remorse-crt-jazz)\.png$/.test(event.image) &&
    /^https:\/\/16colo\.rs\/pack\/[A-Za-z0-9._/-]+$/.test(event.source) && typeof event.title === 'string') {
    appendEvent(event.room,{type:'art',title:event.title,image:event.image,source:event.source});
  } else if (event.type === 'pm' && accountPattern.test(event.peer)) {
    const key = 'pm:' + event.peer;
    state.peers.set(key, event.name);
    appendEvent(key, {name: event.direction === 'out' ? state.own?.name || 'You' : event.name,
      text: event.text, type: 'pm'});
    drawNavigation();
  } else if (event.type === 'pm_open' && accountPattern.test(event.peer)) {
    const key = 'pm:' + event.peer;
    state.peers.set(key, event.name);
    setView(key);
  } else if (event.type === 'pm_error') {
    notice(event.error);
  } else if (event.type === 'menu' && Array.isArray(event.choices) && Array.isArray(event.lines)) {
    showMenu(event);
  }
}
function processLine(line) {
  if (line.startsWith('UI | ')) {
    try {processUI(JSON.parse(line.slice(5)));} catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
    return;
  }
  const channels = /^CHANNELS \| focus[ =](#[a-z0-9-]+) \| (.*)$/.exec(line);
  if (channels) {
    const joined = new Set(channels[2].split(' ').filter(room => roomPattern.test(room)));
    for (const old of state.joined) {
      if (joined.has(old)) continue;
      for (const map of [state.rooms, state.logs, state.unread, state.drafts]) map.delete(old);
      if (state.view === old) $('message').value = '';
    }
    state.joined = joined;
    const change = state.room !== channels[1];
    state.room = channels[1];
    if (change && !state.view.startsWith('pm:')) setView(state.room);
    else drawNavigation();
    return;
  }
  if (line.startsWith('TYPE | ') || line.startsWith('ETERNAL LINK |') || line.startsWith('Room: #') ||
      line.startsWith('SETTINGS | ') ||
      line.startsWith('ROOM CANVAS |') || /^\|.*\|$/.test(line)) return;
  // The hub emits structured PMs for this client. Keep older PM lines out of room transcripts.
  if (line.startsWith('[PM ')) return;
  let room = state.room;
  const target = /^\[ROOM (#[a-z0-9-]+)\] (.*)$/.exec(line);
  if (target) {room = target[1];line = target[2];}
  if (state.joined.size && !state.joined.has(room)) return;
  const message = /^<([^>]+)> (.*)$/.exec(line);
  if (message) appendEvent(room, {name: message[1], text: message[2]});
  else appendEvent(room, {text: line, type: line.startsWith('* ') ? 'action'
      : /^(TABLE|BLACKJACK|TRIVIA|Trivia|CATCH-UP|PUBLIC NOTICE)/.test(line) ? 'heading' : ''});
}

class ApiError extends Error {
  constructor(message, status) {super(message);this.status = status;}
}
async function api(operation, data, bootstrap = false) {
  const options = {credentials:'same-origin',cache:'no-store'};
  if (bootstrap) options.headers = {'X-Eternal-View':'bootstrap'};
  if (data !== undefined) {
    options.method = 'POST';
    options.headers = {'Content-Type':'application/json'};
    options.body = JSON.stringify({...data, csrf:state.csrf});
  }
  const response = await fetch('api/' + operation, options);
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(result.error || 'The chat gateway is unavailable.', response.status);
  return result;
}
function notice(message = '') {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}
let homepagePromotion = {text:"",channel:""};
let featuredRoom = "";

function goOnline() {
  state.generation += 1;
  state.live = true;
  $('connection').textContent = 'Connected';
  $('connection').classList.add('online');
  $('signin').hidden = true;
  $('homepage-promotion').hidden = true;
  $('lounge').hidden = false;
  refreshBanners();
  $('logout').hidden = false;
  drawPanels();
  setView(state.room);
}
function goOffline(error = '') {
  state.generation += 1;
  state.live = false;
  state.csrf = '';
  state.room = state.view = '#lobby';
  state.joined.clear();
  for (const map of [state.rooms, state.peers, state.logs, state.unread, state.drafts]) map.clear();
  state.own = null;
  state.pendingMenu = '';
  $('message').value = '';
  $('messages').replaceChildren();
  $('roster').replaceChildren();
  $('memo').replaceChildren();
  $('handle').textContent = 'Caller';
  $('board').textContent = '';
  $('own-avatar').textContent = 'EL';
  $('connection').textContent = 'Signed out';
  $('connection').classList.remove('online');
  $('signin').hidden = false;
  $('announcement').hidden = true;
  $('lounge').hidden = true;
  refreshBanners();
  $('logout').hidden = true;
  $('games').hidden = false;
  $('dm-heading').hidden = false;
  $('login-error').textContent = error;
  $('login-error').hidden = !error;
  closePanel();
}
function deliver(result) {
  state.csrf = result.csrf;
  for (const line of result.lines) processLine(line);
  if (state.live && featuredRoom && state.joined.size) {
    const room = featuredRoom;
    featuredRoom = '';
    if (state.room !== '#'+room) send('/join '+room);
  }
}
async function poll(generation) {
  if (!state.live || generation !== state.generation) return;
  let delay = 750;
  try {
    const result = await api('poll');
    if (generation !== state.generation) return;
    if (result.ended) {goOffline(sessionEnded());return;}
    if ($('connection').textContent === 'Reconnecting') {
      $('connection').textContent = 'Connected';
      $('connection').classList.add('online');
      notice();
    }
    deliver(result);
  } catch (error) {
    if (generation !== state.generation) return;
    if (error.status === 401) {goOffline(sessionEnded());return;}
    $('connection').textContent = 'Reconnecting';
    $('connection').classList.remove('online');
    notice('Connection interrupted. Your draft is still here.');
    delay = 2500;
  }
  if (state.live && generation === state.generation) setTimeout(() => poll(generation), delay);
}
function sessionEnded() {
  return state.own?.guest ? 'Your guest session ended. You can join again below.'
    : 'Your chat session ended. Get a new code from your BBS to rejoin.';
}
async function send(line) {
  if (!state.live) return false;
  if (line.length > 300 || /[^\x20-\x7e]/.test(line)) {
    notice('Use one line of up to 300 standard keyboard characters.');
    return false;
  }
  try {await api('send', {line});notice();return true;}
  catch (error) {notice(error.message);return false;}
}

$('login').addEventListener('submit', async event => {
  event.preventDefault();
  const code = $('code').value.trim();
  if (!/^[A-Za-z0-9_-]{43}$/.test(code)) {
    $('login-error').textContent = 'Paste the full one-time code from your BBS.';
    $('login-error').hidden = false;
    return;
  }
  event.submitter.disabled = true;
  $('guest').disabled = true;
  $('login-error').hidden = true;
  try {
    const result = await api('login', {code});
    state.csrf = result.csrf;
    $('code').value = '';
    goOnline();
    poll(state.generation);
    $('message').focus();
  } catch (error) {
    $('login-error').textContent = error.message;
    $('login-error').hidden = false;
  } finally {event.submitter.disabled = false;$('guest').disabled = false;}
});
$('guest-login').addEventListener('submit', async event => {
  event.preventDefault();
  const button = $('login').querySelector('button[type="submit"],button');
  $('guest').disabled = true;
  button.disabled = true;
  $('login-error').hidden = true;
  try {
    const result = await api('guest', {guest_name: $('guest-name').value});
    state.csrf = result.csrf;
    $('guest-name').value = '';
    $('code').value = '';
    goOnline();
    poll(state.generation);
    $('message').focus();
  } catch (error) {
    $('login-error').textContent = error.message;
    $('login-error').hidden = false;
  } finally {$('guest').disabled = false;button.disabled = false;}
});
$('compose').addEventListener('submit', async event => {
  event.preventDefault();
  const message = $('message').value;
  if (!message.trim()) return;
  const view = state.view;
  const line = view.startsWith('pm:') && !message.startsWith('/') ? '/pm ' + view.slice(3) + ' ' + message : message;
  event.submitter.disabled = true;
  if (await send(line) && state.view === view && $('message').value === message) $('message').value = '';
  event.submitter.disabled = false;
});
$('message').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.isComposing && !event.shiftKey) {
    event.preventDefault();
    const submit = $('compose').querySelector('button[type="submit"]');
    if (!submit.disabled) $('compose').requestSubmit(submit);
  }
});
$('icebreaker').addEventListener('click', () => {
  const draft = $('message');
  if (!draft.value.trim()) draft.value = roomGuides[state.view]?.[4] || '';
  draft.focus();
});
$('logout').addEventListener('click', async () => {
  try {await api('logout', {});} catch (error) {
    if (error.status !== 403) {notice('Sign-out could not reach the server. Try again.');return;}
  }
  goOffline();
});
$('browse').addEventListener('click', () => directory());
$('channel-tools').addEventListener('click', () => {
  const items = [button('Browse rooms', () => directory())];
  if (!state.own?.guest) {
    items.push(button('Create an invite-only room', newRoom));
    if (state.rooms.get(state.room)?.operator) items.push(button('Invite a caller', invite));
  }
  if (state.view.startsWith('pm:')) items.unshift(button('Return to ' + state.room, () => {
    closePanel();setView(state.room);
  }));
  else if (state.room !== '#lobby') items.push(button('Leave ' + state.room, () => {
    closePanel();send('/part ' + state.room);
  }));
  showPanel('Channel options', items);
});
$('format-message').addEventListener('click', formatMessage);
$('actions').addEventListener('click', () => commandPanel('Room actions', [
  ['Wave hello', '/wave'], ['Pour coffee', '/coffee'], ['Cheer', '/cheer'], ['Raise a toast', '/toast'], ['Salute', '/salute']
]));
$('games').addEventListener('click', () => commandPanel('Chat games', [
  ['Start a trivia round', '/trivia'], ['My trivia score', '/score'],
  ['Join blackjack · 10 play points', '/blackjack join 10'], ['Hit', '/blackjack hit'],
  ['Stand', '/blackjack stand'], ['Leave hand', '/blackjack leave'], ['Play points balance', '/blackjack points']
]));
$('commands').addEventListener('click', () => commandPanel('Chat commands', state.own?.guest ? [
  ['Open help', '/help'], ['Talk to Dialtone','!bot'], ['World news','!news world'], ['BBS scene news','!news scene'], ['Tell a joke','!joke'], ['ANSI gallery','!art list']
] : [
  ['Open help', '/help'], ['Talk to Dialtone','!bot'], ['World news','!news world'], ['BBS scene news','!news scene'], ['Tell a joke','!joke'], ['ANSI gallery','!art list'], ['Catch up on public chat', '/catchup'], ['Show mentions', '/mentions'],
  ['Go to the IRC relay', '/join irc'], ['Show the room canvas', '/canvas']
]));
$('mobile-channels').addEventListener('click', () => {state.mobileChannels = !state.mobileChannels;drawPanels();});
$('roster-toggle').addEventListener('click', () => {state.people = !state.people;drawPanels();});
narrow.addEventListener('change', drawPanels);
compact.addEventListener('change', () => {state.people = !compact.matches;drawPanels();});
$('jump').addEventListener('click', latest);
$('dismiss-starter').addEventListener('click', () => {
  if (!Object.hasOwn(roomGuides, state.view)) return;
  dismissedStarters.add(state.view);
  try {localStorage.setItem(starterStorageKey, JSON.stringify([...dismissedStarters]));} catch {}
  drawRoom();
  $('message').focus();
});
$('messages').addEventListener('scroll', () => {if (nearBottom()) $('jump').hidden = true;}, {passive:true});
drawPanels();
api('poll', undefined, true).then(result => {
  if (!result.ended && !state.live) {
    goOnline();
    deliver(result);
    poll(state.generation);
  }
}).catch(() => {});


if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('sw.js').catch(() => {});
}
let installPrompt;
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();
  installPrompt = event;
  $('install-app').hidden = false;
});
window.addEventListener('appinstalled', () => {
  installPrompt = undefined;
  $('install-app').hidden = true;
});
$('install-app').addEventListener('click', async () => {
  if (!installPrompt) return;
  const prompt = installPrompt;
  installPrompt = undefined;
  $('install-app').hidden = true;
  try {await prompt.prompt();} catch {}
});


function drawHomepagePromotion() {
  const button = $('promotion-channel');
  $('promotion-message').textContent = homepagePromotion.text;
  button.hidden = !homepagePromotion.channel;
  button.textContent = featuredRoom === homepagePromotion.channel
    ? `#${homepagePromotion.channel} selected - sign in to join`
    : `Join #${homepagePromotion.channel}`;
  $('homepage-promotion').hidden = state.live || !(homepagePromotion.text || homepagePromotion.channel);
}
$('promotion-channel').addEventListener('click', () => {
  if (!homepagePromotion.channel || state.live) return;
  featuredRoom = homepagePromotion.channel;
  drawHomepagePromotion();
  $('guest-name').focus();
});

async function refreshBanners() {
  const connected = state.live;
  const generation = state.generation;
  $('announcement').hidden = !connected || !$('announcement').textContent;
  $('homepage-promotion').hidden = connected || !(homepagePromotion.text || homepagePromotion.channel);
  try {
    const response = await fetch(connected ? 'api/announcement' : 'api/homepage-promotion', {cache:'no-store'});
    if (!response.ok) return;
    const {text,channel} = await response.json();
    if (typeof text !== 'string' || state.generation !== generation || state.live !== connected) return;
    if (connected) {
      const bar = $('announcement');
      if (bar.textContent !== text) bar.textContent = text;
      bar.hidden = !text;
    } else {
      const room = typeof channel === 'string' && channel !== 'irc' && publicRooms.includes('#'+channel) ? channel : '';
      if (featuredRoom && featuredRoom !== room) featuredRoom = '';
      homepagePromotion = {text,channel:room};
      drawHomepagePromotion();
    }
  } catch {
    // Chat and sign-in work independently of the banners.
  }
}
refreshBanners();
setInterval(refreshBanners, 60000);
