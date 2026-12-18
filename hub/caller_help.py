"""Task-oriented help; the hub owns commands and authorization on every client."""
PAGES=(
 ('QUICK START',[
  'CHAT        Send a message with Enter. Example: Hello everyone!',
  'FORMATTING  /format shows color tags and symbols.',
  'PRIVATE     Tab opens PMs and returns. Example: /pm Amy@board Hi!', '',
  'ROOMS       /rooms lists rooms. Example: /switch #retro', '',
  'HOST BOT    @Dialtone hello | !bot | !joke | !topic | !news | !site',
  'GALLERY     Join #ansi and use !art list or !art NAME.',
  'ONLINE      Empty Enter: room roster. A: all online. Example: /who',
  'SETTINGS    /settings opens the layout picker. Example: 2 then S', '',
  'LEAVE       /quit returns to the BBS. /ghost saves public catch-up.', '',
  'WEB CHAT    /web gets a one-time code for link.eternalbbs.com/chat/.',
  'Enter returns to public chat with its draft and transcript position.',
  'Left/Right or N/P: page. Keys 1-7 jump directly to a task.']),
 ('ROOMS',[
  '/rooms          Browse public rooms; join by number. N creates one.',
  '/join #retro    Open a room. /switch #retro focuses a joined room.',
  '/channels       Joined rooms and unread messages. /part #retro leaves.',
  '/here           Room roster. Gray ~Nick is a ghost in the compact grid.',
  '/room           Owner, operators, topic, memo and available controls.', '',
  '/create public lounge | Evening chat | Be kind to each other',
  '/create invite quiet | Private chat | Invitation required',
  'Invite-only rooms are visible only to members and invited callers.',
  'Owner: /invite Amy@board   Guest: /join #quiet',
  'Room owners/operators: /topic TEXT, /memo TEXT (- clears either).',
  '/invite Amy@board | /kick Amy | /ban Amy | /unban BOARD/ID',
  '/mode +m or -m: voice required/open. /mode +v Amy or -v Amy.',
  '/mode +o Amy or -o Amy: operator. /owner Amy transfers ownership.',
  '/notice shows the entry notice. Operators: set TEXT or clear.']),
 ('PRIVATE MESSAGES / SAFETY',[
  '/pms            Conversation list; N starts a new message.',
  '/pm Amy         Find an online caller. Choose board if ambiguous.',
  '/pm Amy@board   Open a conversation. Example: /pm Amy@board Hi!', '',
  'To Amy@board >  Plain Enter sends only to that recipient.',
  'Tab             Last public channel <-> last PM view/conversation.',
  'Esc             Conversation -> PM list -> previous public channel.',
  '/back           From any PM view, return directly to public chat.',
  'Public and private drafts are separate. Failed lookup keeps the draft.',
  'PMs are session-only: no public history, archive or IRC relay.', '',
  '/ignore Amy@board  Hide chat, actions and PMs from that caller.',
  '/unignore BOARD/ID  Undo. /ignore lists your ignored callers.',
  '/report BOARD/ID REASON  Report harassment to hub moderators.',
  'Verified board sysop: /boardmod ID or /boardunmod ID.',
  'Board moderation: /boardmute ID /boardunmute ID /boardkick ID.']),
 ('ACTIONS / PRESENCE / CATCH-UP',[
  '/hug Amy        * YourName hugs Amy. (public to the active room)',
  '/highfive Amy   /wave Amy   /cheer Amy   /coffee Amy',
  '/me waves to everyone  Free-form public action; wraps like chat.',
  '/profile city Norfolk  /profile country US  Use - to clear a field.', '',
  '/who            Online callers. /users Amy includes offline users.',
  '/profile Amy@board  Public profile and hub-verified role labels.',
  '/profile       Edit all public fields. P Preview / S Save / C Cancel.',
  '/afk Coffee  Toggles AFK. /back or typing chat returns; status stays.',
  '/status Playing LORD  Public status. /status - clears it.',
  '/catchup        Up to 50 public messages/actions; never PMs.',
  '/ghost          Release your BBS node; reopen for public missed chat.',
  '/canvas         Shared art. /blackjack join 10 uses play points only.',
  'Ghost visibility: native follows BBS logout; doors use a 120s lease.']),
 ('APPEARANCE / TERMINAL',[
  'OPEN        /settings opens Caller Settings; changes are staged.', '',
  '1           Switchboard (default): aligned time, caller and message.',
  '2           Corner Booth: gives the conversation more width.',
  '3           Night Shift: puts the pinned memo above the input.', '',
  'SELECT      1-3 selects layout; H toggles sidebar. Arrows/Tab move.',
  'S           Save & Return saves layout/sidebar and returns.',
  'C / Esc     Cancel discards unsaved changes and returns.',
  'R           Reset to Default selects Switchboard; S saves it.', '',
  'FALLBACK    /layout scroll for scrolling; /layout split returns.',
  'BORDERS     /borders ascii or /borders cp437 for classic art.',
  'STATUS ROW  /height 24 reserves a row; /height 25 restores it.']),
 ('SYSOP TOOLS',[
  '/linkstatus     Dedicated hub/board/activity dashboard.',
  'R Refresh | Left/Right or P/N: board pages | Enter: chat.',
  'Requires hub-verified Board Sysop or Network Staff authorization.',
  'A display name never grants authority. Ask the hub master for roles.', '',
  'Active callers are authenticated sessions; ghosts count separately.',
  'Board links are inferred from callers: zero callers = UNKNOWN.',
  'Daily activity uses UTC; entries differ from unique callers.',
  'Board Sysops see their board activity; Network Staff see all totals.',
  'No PM contents, private-room details, keys or credentials are shown.', '',
  '/settings connection  Local sysop connection setup where supported.',
  '/notice set {cyan}Welcome{reset} :heart: | /notice clear',
  '/gathering #ROOM board BOARD | user BOARD/ID | clear',
  '/defaultroom #ROOM | clear: fresh-entry default for your own BBS.']),
 ('CHAT GAMES AND ACTIONS',[
  'TRIVIA      /trivia starts a 45-second room round.',
  '            /answer TEXT submits your answer. /score shows your score.', '',
  'BLACKJACK   /blackjack join 10 starts a hand in a public room.',
  '            /blackjack hit | stand | leave | points',
  '            /panel blackjack opens the table in an ANSI client.',
  '            Play points only. No cash or prizes.', '',
  'ACTIONS     /wave   /cheer   /highfive   /coffee   /toast   /salute',
  '            Add a handle, e.g. /highfive Amy@board.',
  '            /me TEXT writes a custom room action.',
  '            /action list shows custom room actions.'])
)

def show(hub,caller,arg):
    page=int(arg) if arg.isdigit() else 1;page=min(max(1,page),len(PAGES))
    title,lines=PAGES[page-1]
    # Room controls expose current permissions; commands are still enforced on hub.
    if page==2 and not hub.room_operator(caller,caller.room):
        lines=lines[:9]+['Ask a room operator for topic, memo, invites or moderation changes.',
                       'Create your own room for room-scoped owner controls.']
    choices=[dict(key='P',label='Previous',command='/help '+str(max(1,page-1))),
             dict(key='N',label='Next',command='/help '+str(min(len(PAGES),page+1)))]
    choices += [dict(key=str(n),label=PAGES[n-1][0],command='/help '+str(n)) for n in range(1,len(PAGES)+1)]
    hub.menu(caller,'Help','HELP / '+title,lines,choices,page,len(PAGES))
