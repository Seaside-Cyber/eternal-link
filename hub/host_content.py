"""Editable seed material for Switchboard, Eternal Link's community host."""

GREETINGS = (
    "Welcome aboard, {name}! The modem's warm and the coffee's questionable.",
    "Hey {name}, pull up a terminal. What have you been dialing into lately?",
    "Good to see you, {name}. No busy signal here tonight!",
    "Incoming caller: {name}. Handshake complete. Glad you made it.",
    "Welcome to the link, {name}. What's on your mind today?",
    "{name} just found the best use for a perfectly good keyboard. Welcome!",
    "Hey {name}! The virtual jukebox is running. What should be playing?",
    "Greetings, {name}. Mind the stack of floppies on your way in.",
)

TOPICS = {
    'lobby': (
        "What was the first BBS you ever called?",
        "If you could bring back one feature of the 90s Internet, what would it be?",
        "What did your first online handle mean?",
        "What's one new thing you've discovered in the retro scene lately?",
    ),
    'retro': (
        "What was your first computer, and what did you do with it?",
        "Sound Blaster or Gravis Ultrasound? Defend your choice.",
        "Which piece of hardware do you wish you'd never sold?",
        "What was the first game you stayed up way too late playing?",
        "What 80s or 90s album is still in your rotation?",
    ),
    'ansi': (
        "Which ANSI art group first made you stop scrolling?",
        "What's your favorite ANSI editor, old or new?",
        "Does anyone have an artpack they'd recommend to a new caller?",
    ),
    'doors': (
        "LORD, TradeWars, BRE or something obscure? What's your favorite door?",
        "What's your best door-game rivalry story?",
    ),
    'majormud': (
        "What's your favorite MajorMUD class and why?",
        "MegaMUD or manual exploring? What's your current setup?",
        "Which MajorMUD quest or zone brings back the best memories?",
    ),
    'help': (
        "New to BBSes? Ask me about terminal clients, ANSI, doors or finding boards.",
        "Sysops: what part of setting up a board took the most patience?",
    ),
    'off-topic': (
        "Which movie would you put on a Friday-night VHS rental list?",
        "What snack belongs next to a keyboard that has seen better days?",
        "What was the best arcade cabinet at your local hangout?",
        "If you could spend a weekend in any year of the 80s or 90s, which?",
    ),
}

JOKES = (
    "My modem and I had a falling out. We couldn't establish a connection.",
    "I told my 486 to multitask. It said, 'Pick a task.'",
    "There are 10 kinds of people: those who understand binary and those who don't.",
    "My C:\\ drive and my A:\\ drive got into an argument. It was a floppy diskussion.",
    "Never argue with DOS. It always gets the last command.",
    "The 90s called. They want their RAM back. Both megabytes.",
    "A sysop's favorite exercise? Running a board.",
    "I used to think 640K was enough. Then someone opened another browser tab.",
    "Why did the ASCII artist bring a pencil? In case the drawing was sketchy.",
    "Why do old computers make such good friends? They remember every byte.",
    "My joystick is on strike. It refuses to take direction.",
    "The floppy disk went to therapy. Too many unresolved sectors.",
    "I bought a second monitor so I could see twice as much waiting.",
    "My password expired. It never even got to see the new millennium.",
    "A dial-up connection walks into a bar. Three minutes later, it orders.",
    "The most satisfying 90s sound? A successful connection. The second? The phone bill coming in under budget.",
    "My ZIP file is very organized. It keeps everything together under pressure.",
    "Why did the router go retro? It was tired of dropping packets and wanted to drop mixtapes.",
    "The sysop's dinner went cold. Somebody said 'just one more caller.'",
    "My CRT has a bright future. A slightly curved one, but bright.",
    "Why did the CD-ROM refuse to edit its autobiography? It was read-only.",
    "My old computer has great timing. It always knows when to ask for a system disk.",
    "A 56K modem walks into a gigabit connection. 'Back in my day...'",
    "The BBS had a really good day. All of its callers were outstanding in their fields. Especially baud rate.",
)

SITES = (
    ("Eternal BBS - explore the BBS network and browser terminal", "https://eternalbbs.com/"),
    ("BBS Scene Observatory - explore the active BBS scene", "https://scene.eternalbbs.com/"),
    ("Sixteen Colors - browse ANSI and ASCII artpacks", "https://16colo.rs/"),
    ("Demozoo - demoscene productions, groups, and history", "https://demozoo.org/"),
    ("The Major BBS - software and community resources", "https://www.themajorbbs.com/"),
    ("Telnet BBS Guide - discover boards to call", "https://www.telnetbbsguide.com/"),
    ("Eternal Link - connect your board and chat from the browser", "https://eternalbbs.com/eternal-link/"),
)

BOARDS = (
    "Eternal BBS (Synchronet): bbs.eternalbbs.com:2323 | https://eternalbbs.com/",
    "Eternal Underground (MajorBBS): mbbs.eternalbbs.com:2323 | https://eternalbbs.com/underground.html",
)

# Yearly holidays; Thanksgiving is calculated as the fourth Thursday of November.
HOLIDAYS = (
    ("01-01", "New Year's Day", "Happy New Year! May your uptime exceed your New Year's resolutions."),
    ("02-14", "Valentine's Day", "Happy Valentine's Day! You're all 100% compatible with this terminal."),
    ("07-04", "Independence Day (US)", "Happy Fourth to our US callers. Keep the fireworks away from the cables."),
    ("10-31", "Halloween", "Happy Halloween! Beware the ghost in the modem."),
    ("12-24", "Christmas Eve", "Merry Christmas Eve! Hope there's a suspiciously rectangular box under the tree."),
    ("12-25", "Christmas Day", "Merry Christmas to everyone celebrating! Wishing you a warm terminal and good company."),
    ("12-31", "New Year's Eve", "Happy New Year's Eve! Here's to another year of good calls and strange baud rates."),
)

# Topic-aware remarks. Each invitation gives humans something to answer.
CONVERSATION = (
    (r'\b(hi|hey|hello|hiya|yo|howdy|greetings|morning|evening)\b', (
        "Hey there! The room's open and the coffee's on. What are you up to?",
        "Well, look who made the handshake. How's your day going?")),
    (r'\b(how are you|how.?s it going|how are things|what.?s up)\b', (
        "All bits accounted for, thanks. Any fun projects on your workbench?",
        "Uptime good, nostalgia levels dangerously high. How about you?")),
    (r'\b(thanks|thank you|cheers)\b', ("Any time! That's what the switchboard is here for.", "Glad to help. Stay a while!")),
    (r'\b(ansi|ascii|artpack|acid|ice|ansim|pablodraw|moebius)\b', (
        "Textmode art has a magic of its own. What's an artpack everyone should see?",
        "A whole scene built around 80 columns. How great is that? Do you draw, or collect?")),
    (r'\b(majormud|megamud|mud|warrior|bard|quest|cleric|leveling|level)\b', (
        "MajorMUD players know the fine art of 'just one more loop.' What class are you playing?",
        "The best part of a realm is the people in it. Exploring solo or hunting with a party?")),
    (r'\b(lord|tradewars|barren realms|lunatix|door game|doors|bre)\b', (
        "Nothing builds character like finding out somebody beat your daily score. Which door is your favorite?",
        "Door games are still excellent company. Have you played anything new lately?")),
    (r'\b(modem|dial.up|baud|bbs|sysop|fidonet|synchronet|mystic|worldgroup|majorbbs)\b', (
        "The sound of a handshake still feels like the start of an adventure. What board got you hooked?",
        "Running a BBS is equal parts tinkering and hospitality. What software are you using?")),
    (r'\b(dos|386|486|pentium|amiga|commodore|atari|apple|ibm|windows|linux|mac|computer|hardware)\b', (
        "Now we're speaking my language. What's the one machine you'd love to have on your desk again?",
        "Half the fun used to be getting it working. What's your favorite hardware era?")),
    (r'\b(music|song|album|band|cassette|mixtape|cd|radio)\b', (
        "A mixtape was a serious commitment. What's the first track on yours?",
        "I'll take a good album and a late-night terminal session. What's in your rotation?")),
    (r'\b(movie|film|vhs|video|tv|television|cartoon|arcade|nintendo|sega|game)\b', (
        "That sounds like a solid Friday night in the 90s. What's your all-time favorite?",
        "Remember when picking a rental was half the evening? What's worth revisiting?")),
    (r'\b(work|project|build|coding|programming|code|server|network)\b', (
        "A project that works on the first try is suspicious. What are you building?",
        "The rabbit hole is officially open. What's the next milestone?")),
    (r'\b(sad|rough|lonely|tired|bad day|stressed)\b', (
        "Sounds like a long day. A little good company can help. Want to talk about it?",)),
    (r'\b(good night|goodbye|bye|later|gn)\b', ("Catch you on the next call. Take care!",)),
)

HELP_RESPONSES = (
    (r'\b(link|enroll|key|board key|connect.*board|install.*door)\b', "Sysops: request a key at https://link.eternalbbs.com/enroll/ and follow your platform's setup guide at https://eternalbbs.com/eternal-link/. Keep the key private."),
    (r'\b(guest|sign.?in|login|web chat|browser)\b', "Visit https://link.eternalbbs.com/chat/ to chat as a guest. On your BBS, /web gets a one-use browser sign-in code. The code expires in five minutes."),
    (r'\b(private|pm|invite|room|channel)\b', "Try /rooms, /join #retro, /pm HANDLE, or /create invite NAME. Private rooms require a BBS account. /help lists more."),
    (r'\b(ansi|garbled|hash|symbols|characters|encoding)\b', "Try an ANSI-capable terminal such as SyncTERM with 80 columns and CP437. In Eternal Link, /settings lets you choose a layout. Check your terminal's character set if art looks garbled."),
    (r'\b(windows|setup|ioexception|mystic|door.sys)\b', "For Windows Mystic setup, try the diagnostic build and --setup --debug locally. Use a fresh per-node DOOR.SYS. See https://eternalbbs.com/eternal-link/faq/#windows."),
    (r'\b(dns|internet|wifi|wi.fi|network|connection|offline|timeout)\b', "Check whether other sites load, confirm the hostname and port, then test reachability. If only one service fails, its server or firewall may be the issue. What OS and error are you seeing?"),
    (r'\b(tls|certificate|ssl)\b', "Check the system date and time, hostname and certificate trust store. Keep TLS verification enabled. What exact error do you see?"),
    (r'\b(slow|performance|freeze|frozen|crash|memory|ram|cpu)\b', "Save your work, then check CPU, memory and disk activity in Task Manager or your system monitor. Is one program consuming resources or does the whole machine slow down?"),
    (r'\b(backup|disk|drive|storage|files|restore)\b', "Start by checking available disk space and making a backup of important files. If a disk is reporting errors, avoid unnecessary writes and check its health before attempting repair."),
    (r'\b(password|security|phishing|malware|virus)\b', "Use unique passwords and MFA where available. If you suspect malware or phishing, avoid entering credentials, disconnect if appropriate, and use a trusted security tool. What happened?"),
    (r'\b(telnet|ssh|bbs|terminal)\b', "Telnet is a classic way to call a BBS. SSH and HTTPS encrypt the connection if supported. A terminal like SyncTERM understands the ANSI and CP437 art used by many boards."),
    (r'\b(ip|port|router|gateway)\b', "A hostname identifies a service's address, and a port identifies the service listening there. For a BBS, enter the published hostname and port into your terminal."),
)

# Original, small text-mode pieces for display in the room.  Full-size artist
# artpacks can be browsed at Sixteen Colors; add other pieces only with rights.
ART = {
    'modem': ('The Handshake', (
        ' {cyan}  __________________________{reset}',
        ' {cyan} /{white}  DIALTONE  56K  MODEM    {cyan}\\{reset}',
        ' {cyan}| {green}:spark: :spark: :spark: {yellow}:spark: {red}:spark: {white}CD RD SD TX RX {cyan}|{reset}',
        ' {cyan}| {white}________________________{cyan} |{reset}',
        ' {cyan}\\__________________________/{reset}',
        ' {magenta}     CONNECT 57600 / V.90{reset}',
    )),
    'night': ('Midnight on the Link', (
        ' {blue}      .             {white}:star:       {reset}',
        ' {magenta}        {white}:star:        {blue}.       .{reset}',
        ' {magenta}      .-========-.{reset}',
        ' {magenta}  .-={red}============={magenta}=-.{reset}',
        ' {cyan}~~~~~{magenta}=============={cyan}~~~~~~~{reset}',
        ' {blue}~~{cyan}~~~~~{blue}~~{cyan}~~~~~{blue}~~{cyan}~~~~~{reset}',
    )),
    'realm': ('Gate of the Realm', (
        ' {white}    _   _   _     _   _   _{reset}',
        ' {white}   | |_| |_| |   | |_| |_| |{reset}',
        ' {white}   | {blue}:shade: {cyan}:shade: {white} |___| {blue}:shade: {cyan}:shade: {white} |{reset}',
        ' {white}   |     {yellow} /\\  /\\ {white}      |{reset}',
        ' {white}   |     {yellow}| {red}:spark:  :spark: {yellow}| {white}     |{reset}',
        ' {green} __{white}|_____{yellow}|_____|{white}______|{green}__{reset}',
    )),
}

# Curated ANSI archive references and compact terminal previews rendered from existing gallery images.
ARCHIVE_ART = {
    'rock': ('The Rock - Burps / ACiD Productions (1996)', 'https://eternalbbs.com/assets/gallery/acid-the-rock.png', 'https://16colo.rs/pack/acid-50a/BS-ROCK1.ANS', ('                                {reset}', '                                {reset}', '                                {reset}', '                  {magenta}:block:             {reset}', '    {magenta}:block::block:  :block::block::block: :block::block: :block::block::block:{white}:block:{magenta}:block: :block:{white}:block::block:{magenta}:block:  :block::block::block:  {reset}', '  {white}:block:{magenta}:block::block:{white}:block:{magenta}:block:{white}:block:{magenta}:block: {white}:block:{magenta}:block:{white}:block::block:{magenta}:block:{white}:block: :block::block:     :block:{magenta}:block:{white}:block::block: :block:{magenta}:block: {reset}', ' {white}:block::block: :block::block:{magenta}:block:{white}:block:  {magenta}:block: {white}:block:{magenta}:block:{white}:block::block: :block:{magenta}:block: :block:{white}:block: :block::block:{magenta}:block:{white}:block:{magenta}:block::block:{white}:block:  {reset}', ' {white}:block:{magenta}:block: {white}:block:{magenta}:block:{white}:block::block: :block:{magenta}:block:{white}:block::block:{magenta}:block:{white}:block:{magenta}:block::block:{white}:block: {blue}:block:{white}:block::block: :block:{magenta}:block::block:{white}:block: :block::block:  {reset}', ' {magenta}:block::block::block::block: :block::block::block:{white}:block: :block:{magenta}:block: {white}:block:{magenta}:block::block::block:{blue}:block::block:{magenta}:block::block::block:{white}:block: {magenta}:block::block::block::block::block:  {reset}', '{blue}:block::block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block::block::block: :block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block::block::block::block::block::block: {reset}', '{magenta}:block::block::block::block::block::block::block::block::block:{blue}:block::block::block::block::block::block:{magenta}:block::block::block::block:{blue}:block::block::block::block:{magenta}:block:{blue}:block::block:{magenta}:block::block::block:{blue}:block::block::block:{reset}', '{magenta}:block::block::block::block:{blue}:block::block:{magenta}:block::block::block:{blue}:block::block:  :block::block:{magenta}:block::block::block::block::block:{blue}:block::block::block::block::block::block::block:{magenta}:block::block::block:{blue}:block::block:{reset}', '{magenta}:block::block::block::block::block:{blue}:block::block::block:{magenta}:block:{blue}:block:    :block:{magenta}:block::block::block::block::block:{blue}:block::block::block::block::block: :block:{magenta}:block::block::block::block:{blue}:block:{reset}', '{magenta}:block::block::block::block::block:{blue}:block::block::block::block: :block: :block: :block::block:{magenta}:block::block:{blue}:block::block::block::block::block::block: :block:{magenta}:block::block::block::block:{blue}:block::block:{reset}', '{blue}:block:{magenta}:block::block::block::block:{blue}:block::block:{magenta}:block:{blue}:block:   :block: :block::block::block::block::block:    :block::block::block:{magenta}:block::block::block:{blue}:block::block::block:{reset}')),
    'matrix': ('Matrix - Isosceles / iCE Advertisements (1994)', 'https://eternalbbs.com/assets/gallery/ice-matrix.png', 'https://16colo.rs/pack/ice-9412/IK-MTRX.ICE', ('{red}:block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block::block:{white}:block::block::block::block::block::block::block::block:{reset}', '{white}:block: {red}:block::block::block::block::block::block::block::block::block::block:  :block::block::block::block::block::block::block::block::block::block: {white}:block::block::block::block::block::block::block:{reset}', '{magenta}:block:{white}:block:{red}:block::block::block::block::block::block::block::block:   :block::block::block::block::block::block:  :block::block::block::block: {white}:block::block::block::block::block::block:{reset}', '{white}:block:{magenta}:block:{red}:block::block::block::block::block::block::block:    :block::block::block::block::block::block:    :block::block::block:{magenta}:block:{white}:block::block::block:{magenta}:block::block:{reset}', '{white}:block:{magenta}:block:{red}:block::block::block::block::block:      :block::block::block::block::block:      :block::block: {magenta}:block::block::block::block::block:{reset}', '{white}:block:{magenta}:block:{red}:block::block::block::block:    {blue}:block::block:  {red}:block: :block:        :block::block:  {magenta}:block::block::block:{reset}', '{magenta}:block:{red}:block::block:      {blue}:block::block::block:       :block::block:     {red}:block:     {reset}', '{red}:block::block:      {blue}:block::block::block::block::block:     :block::block::block::block:     {red}:block: :block::block::block:{reset}', '{red}:block::block::block:  :block::block: :block: {blue}:block::block::block::block::block::block::block::block::block::block::block::block:  {red}:block::block: :block::block::block::block: {reset}', '{red}:block::block::block::block:  :block::block::block::block::block::block:   {blue}:block::block:    {red}:block::block::block:  :block::block::block:   {reset}', '{red}:block::block:       :block::block::block:   {blue}:block::block::block:       {red}:block::block::block::block::block::block: {reset}', '{red}:block::block::block:   {blue}:block::block::block:     :block::block::block::block::block:  :block::block:   {red}:block::block::block::block::block::block:{reset}', '{red}:block::block:    {blue}:block::block::block::block::block::block::block::block::block::block::block::block:{magenta}:block:{blue}:block: :block::block::block:     {red}:block::block::block:{reset}', '   {blue}:block::block::block::block::block::block::block::block::block::block::block::block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block::block::block::block:    {reset}', '{blue}:block::block::block::block:                 :block:          {reset}')),
    'awe': ('AWE - SQ2 / iCE / Blocktronics pack (2008)', 'https://eternalbbs.com/assets/gallery/blocktronics-awe.png', 'https://16colo.rs/pack/blocktronics_ansi_love/sq2-awe0.ans', ('                                {reset}', '                                {reset}', '                                {reset}', '                                {reset}', '         {magenta}:block:                      {reset}', '       {magenta}:block::block: {blue}:block:    {magenta}:block::block:               {reset}', '      {magenta}:block:{blue}:block::block::block::block::block::block::block:{yellow}:block::block:{cyan}:block::block:{magenta}:block:      :block:  {red}:block::block::block: {reset}', ' {red}:block::block: {magenta}:block:{blue}:block::block::block::block::block::block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{blue}:block::block::block:  :block:{magenta}:block::block:{red}:block::block::block: {reset}', ' {red}:block:{magenta}:block::block:{blue}:block::block::block::block::block::block::block::block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block:{magenta}:block:{red}:block::block: {reset}', '{red}:block:{white}:block:{blue}:block::block::block::block::block::block:{magenta}:block::block::block::block:{blue}:block::block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block:{magenta}:block:{white}:block: {reset}', '{magenta}:block:{white}:block:{magenta}:block:{blue}:block::block::block::block::block:{magenta}:block:{yellow}:block:{cyan}:block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block:{cyan}:block::block::block::block::block:{magenta}:block:{blue}:block::block::block:{magenta}:block:{white}:block: {reset}', '{magenta}:block:{cyan}:block:{white}:block::block:{blue}:block::block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block::block:{white}:block:{yellow}:block:{white}:block: {reset}', '{magenta}:block:{cyan}:block::block::block:{white}:block:{magenta}:block:{blue}:block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block:{magenta}:block:{white}:block:{cyan}:block::block:{white}:block:{yellow}:block::block::block: {reset}', '{magenta}:block:{cyan}:block::block::block::block::block:{white}:block:{magenta}:block:{blue}:block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block:{magenta}:block:{blue}:block::block::block:{white}:block::block:{cyan}:block:{yellow}:block::block::block::block: {reset}', ' {cyan}:block::block::block::block::block::block::block:{magenta}:block:{blue}:block::block::block::block::block::block:{magenta}:block:{cyan}:block::block::block::block:{magenta}:block:{blue}:block:{white}:block::block:{yellow}:block:{white}:block:{cyan}:block:{yellow}:block::block:{red}:block:{yellow}:block: {reset}')),
    'jazz': ('CRT Jazz - Cmang and Spinsane / Remorse 1981 (2003)', 'https://eternalbbs.com/assets/gallery/remorse-crt-jazz.png', 'https://16colo.rs/pack/rmrs-50/us-jazz.asc', ('{white}                                {reset}', '{white}        :shade::shade::shade::shade::spark::shade::spark::shade::spark::shade::shade::spark::block::shade::shade::shade::spark:       {reset}', '{white}        :spark::shade::shade::block::shade::shade::block::spark::shade::shade::shade::spark::block::spark::shade::block::shade::spark:      {reset}', '{white}        :spark::spark::spark::spark::shade::shade::shade::spark::shade::block::spark::shade::block::shade::spark::spark::spark:       {reset}', '{white}                   :spark::spark: :spark: :spark: :spark::shade::spark::spark::spark: {reset}', '{white}    :spark::spark:   :spark::spark::spark::spark::spark::spark::shade::spark:  :shade::spark::spark::shade::shade::block::shade::shade::shade::spark::spark::spark: {reset}', '{white}:spark::spark::spark::spark::spark::spark::spark::spark::shade::spark::spark::shade::shade::shade::shade::spark::spark::spark::spark::spark::spark::shade::spark::block::block::spark::spark::shade::shade::spark::shade::spark:{reset}', '{white} :spark::shade::spark::spark::spark: :spark::block::block::block::spark::spark::spark::spark::spark::shade::spark::shade::shade::spark::shade::shade::spark::spark::spark::shade::shade::shade::spark:  {reset}', '{white}:shade::block::block::spark::spark::spark::spark::spark::shade::spark::shade::shade::spark::shade::shade::shade::block::block::shade::shade::shade::block::block::shade::shade::shade::shade::block::shade: :spark::spark:{reset}', '{white}:shade::spark::spark::block::shade::spark:  :spark::spark::shade::shade::shade::shade::block::block::shade::shade::shade::block::block::shade::shade::spark::shade::shade::spark::spark::shade::spark::shade::shade:{reset}', '{white}:spark::shade::shade::spark::spark: :spark:  :spark::spark::shade::shade::shade::shade::shade::shade::shade::shade::shade::spark::shade::block::shade::shade::shade::shade::shade::shade::shade::shade::shade:{reset}', '{white}:shade::spark::shade::spark::spark::spark::shade::shade:   :spark::spark::shade::shade::shade::shade::spark::spark::spark: :spark::spark: :spark: :spark::shade::shade::shade::shade::shade:{reset}', '{white}:shade::shade::spark::shade::shade::shade::shade::shade:  :spark::block::shade::shade::shade::spark:    :spark::block::shade::spark::spark:    :spark::shade::spark:{reset}', '{white}:spark::spark::spark::spark::spark::shade::spark:    :shade::shade::shade:       :shade:  :spark:     :shade::shade:{reset}', '{white}:spark::shade::spark::spark::spark:   :spark:   :spark::spark::shade::shade::spark::spark::spark::spark: :shade::shade::spark::spark::spark::spark::shade::block::block::shade::shade:{reset}')),
}
