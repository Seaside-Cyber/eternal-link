# Dialtone, the Eternal Link host

Dialtone lives in the hub and appears as an automated channel operator in enabled built-in public rooms. Callers on BBSes and the web use the same commands. The bot combines a local content library and seasonal greetings with an optional hosted conversational model. Its voice is that of a considerate regular with the warmth and dry wit of a late-night radio host. General conversation prompts cover everyday life, culture, science, sports, hobbies and the BBS scene. The upgrade preserves custom library entries and existing operator settings.

## Callers

- `@Dialtone hello` or `@Dialtone how do I link my BBS?`: start a conversation. When alone, ordinary greetings and questions can also get a local reply. Prefix a question with `@Dialtone` to use the optional hosted mentor. The Help Desk covers common Eternal Link setup, terminal, networking, Windows, storage and basic security questions.
- `!bot`: list commands. `!joke`, `!topic`, `!news`, `!bbs`, `!site`, `!holiday`: ask for a joke, conversation starter, dated headline, board, resource, or upcoming holiday. Use `!news world`, `!news science`, `!news technology`, `!news culture`, `!news sports`, or `!news scene` to select a subject, and `!events` for world headlines.
- `!art list` in `#ansi`: choose a work. `!art matrix`, `!art rock`, `!art awe` and `!art jazz` show full credited images in the browser and compact color previews with the source link on the traditional doors. `!art modem`, `!art night` and `!art realm` show original miniatures. One shared display per minute. Native ANSI transcripts have limited width/height, so archive previews are intentionally compact.
- `/bot region Europe`: save an optional coarse geographic region with your BBS account. `/bot region` lists accepted regions and your saved value; `/bot region clear` deletes it. Guests can chat but cannot save a region.

Dialtone does not persist conversation text, precise locations, IP addresses, or per-caller interest profiles. If the hosted mentor is enabled, it receives explicitly addressed public-room questions and up to two preceding exchanges with that caller. Known handles, board identities and obvious contact details are removed. Context is held in memory for up to ten minutes. Avoid entering identifying information, passwords or private details. The existing public handle/board identity comes from the hub. Only counts from a fixed topic vocabulary inform future icebreakers. The hub's existing public-room moderation archive policy still applies independently. Private/staff rooms and IRC relay rooms are excluded from the bot's automatic features and observations.

## Bot master and channel services

An administrator grants bot master authority to an existing, verified stable caller account through the private admin socket, not by displayed handle:

```sh
python3 hub/sysop.py --socket /run/eternal-link/admin.sock bot-master 'add BOARD/ID'
python3 hub/sysop.py --socket /run/eternal-link/admin.sock bot 'on'
```

Bot masters can operate the built-in public rooms using the existing topic, memo, notice, kick, ban and room mode commands. They have access to `/bot controls` in chat. The private Hub Master portal also has a Dialtone page for the same content and settings. Independent hubs start with the bot disabled.

| Command | Purpose |
|---|---|
| `/bot status` | View settings and library sizes |
| `/bot on` / `/bot off` | Enable or disable bot |
| `/bot ai on` / `/bot ai off` | Enable or disable hosted conversation (requires private configuration) |
| `/bot aidaily 100` | Set the maximum hosted requests per UTC day (1–100, including failures) |
| `/bot greet off` / `/bot auto off` | Toggle welcomes or quiet-room messages |
| `/bot interval 10` | Quiet minutes before prompting (2–120) |
| `/bot crowd 3` | Maximum active callers for automatic prompts |
| `/bot rooms lobby,retro,ansi,doors,majormud,help,off-topic` | Select built-in public rooms |
| `/bot list joke 1` | List numbered content, page 1 |
| `/bot add joke A new joke` | Save a new joke |
| `/bot add topic retro | What was your first PC?` | Save room-specific discussion prompt |
| `/bot add greeting Hey {name}, welcome aboard!` | Save a welcome |
| `/bot add site Description | https://example.org/` | Add a scene website |
| `/bot add bbs Board name, hostname:port` | Add a board recommendation |
| `/bot add news 2026-12-18 | Headline | https://example.org/news` | Add a dated news brief |
| `/bot add holiday 12-26 | Boxing Day | Happy Boxing Day!` | Add an annual holiday |
| `/bot remove ID` | Remove a content entry |
| `/bot list sources` | Inspect RSS/Atom source status |
| `/bot sourceadd world https://example.org/feed.xml` | Add a public HTTPS source |
| `/bot sourcecategory ID science` | Reclassify an existing feed |
| `/bot sourceoff ID` / `/bot sourceon ID` | Pause or enable a source |
| `/bot sourceremove ID` | Delete a source and its cached headlines |
| `/bot refresh` | Queue background feed refresh |
| `/bot list learning` / `/bot clearlearning` | Inspect or reset anonymous topic counts |
| `/bot say #lobby TEXT` / `/bot brief #lobby` | Post as Dialtone in an active public room |

By default greetings and prompts are limited to quiet rooms with one to three focused, non-AFK callers. Empty rooms, active conversations and moderated channels do not receive unsolicited messages. News feeds are checked in the background every 30 minutes. General news is eligible for seven days and BBS scene headlines for 45 days. Sources include BBC, PBS News, UN News and NASA alongside the original scene feeds; feed errors are reported in the source list. A source must validate over HTTPS, resolve exclusively to public addresses, and return a bounded RSS/Atom response without redirects. Date-specific holiday cheer is calculated from the calendar; annual entries are editable.

## Optional hosted mentor

The default is local-only. A server operator can deploy `hub/host_ai_worker.js` as a Cloudflare Worker with an `AI` binding, Workers AI, a secret named `DIALTONE_TOKEN` containing 64 random hexadecimal characters, and observability disabled. Write `/etc/eternal-link/dialtone-ai.json` with `endpoint` set to the HTTPS Worker `/reply` URL and `token` set to the same secret. Restrict the file to the hub service owner (0600), restart the hub and enable the mentor with `/bot ai on`. Never include the private configuration in a client build or a public repository. The Worker uses the zero-data-retention Gemma model and caps each answer at 256 completion tokens. Daily usage is capped by the hub and visible in `/bot status`. Ordinary room chatter, private rooms and IRC relay traffic do not use hosted inference. If the provider is unavailable or the daily limit is exhausted, Dialtone continues using its local content and help rules. Cloudflare's [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) includes a daily free allocation shared across the Cloudflare account.

## Extending the host

`hub/host_bot.py` handles events, commands and persistent settings. `host_content.py` is the seed library and topic/help response rules, `host_feed.py` is the bounded feed reader, and `host_ai.py` implements the optional hosted mentor. Add features in the dispatch and feature methods; add new structured message types only with older-client fallback. The hub-owned service is not a caller account and never increases board session/message totals. Test with `python3 -m unittest discover -s tests -p test_host_bot.py`.
