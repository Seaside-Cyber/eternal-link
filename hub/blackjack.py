"""Drop-in public tables. Points have no purchase, cash or redemption value."""
import json
import secrets


def total(cards):
    value = sum(min(card, 10) for card in cards)
    aces = cards.count(1)
    while aces and value + 10 <= 21:
        value += 10
        aces -= 1
    return value


def faces(cards):
    return ' '.join({1: 'A', 11: 'J', 12: 'Q', 13: 'K'}.get(n, str(n)) for n in cards)


class Blackjack:
    def __init__(self, db, broadcast, draw=None):
        self.db, self.broadcast = db, broadcast
        self.draw = draw or (lambda: secrets.randbelow(13)+1)
        db.executescript('''
            CREATE TABLE IF NOT EXISTS play_points(caller TEXT PRIMARY KEY, points INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS blackjack(caller TEXT PRIMARY KEY, room TEXT, bet INTEGER, cards TEXT, dealer TEXT);
        ''')

    def points(self, caller):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO play_points VALUES(?,1000)', (caller.id,))
        return self.db.execute('SELECT points FROM play_points WHERE caller=?', (caller.id,)).fetchone()[0]

    def panel(self, room, caller=None):
        hands = self.db.execute('SELECT caller,cards FROM blackjack WHERE room=? ORDER BY caller LIMIT 8', (room,)).fetchall()
        parts = ['BLACKJACK / ' + room, 'Play points only | /blackjack join BET (1-100)']
        # Keep protocol delimiter reserved for rows.
        parts[1] = 'Play points only. /blackjack join BET (1-100)'
        parts += [f'{who}: {faces(json.loads(cards))} ({total(json.loads(cards))})' for who,cards in hands[:4]]
        parts += ['/blackjack hit / stand / leave / points. Chat stays live.']
        line = 'TABLE | ' + ' | '.join(parts)
        if caller is None:
            self.broadcast(room, line)
        else:
            caller.send(line)

    def snapshot(self, caller):
        if self.db.execute('SELECT 1 FROM blackjack WHERE room=? LIMIT 1', (caller.room,)).fetchone():
            hand = self.db.execute('SELECT cards,dealer FROM blackjack WHERE caller=? AND room=?', (caller.id,caller.room)).fetchone()
            if hand:
                cards, dealer = map(json.loads, hand)
                caller.send(f'BLACKJACK | Your cards: {faces(cards)} ({total(cards)}); dealer shows {faces(dealer[:1])}.')
            self.panel(caller.room, caller)

    def command(self, caller, arg):
        verb, _, value = arg.partition(' ')
        points = self.points(caller)
        hand = self.db.execute('SELECT room,bet,cards,dealer FROM blackjack WHERE caller=?', (caller.id,)).fetchone()
        if verb == 'join':
            if hand:
                caller.send('Finish your current blackjack hand first.')
                return
            if not value.isdigit() or not 1 <= int(value) <= min(100, points):
                caller.send('Use /blackjack join BET: 1-100 available play points.')
                return
            if self.db.execute('SELECT count(*) FROM blackjack WHERE room=?', (caller.room,)).fetchone()[0] >= 8:
                caller.send('Table full (8 seats).')
                return
            bet = int(value)
            cards, dealer = [self.draw(), self.draw()], [self.draw(), self.draw()]
            with self.db:
                self.db.execute('UPDATE play_points SET points=points-? WHERE caller=?', (bet,caller.id))
                self.db.execute('INSERT INTO blackjack VALUES(?,?,?,?,?)', (caller.id,caller.room,bet,json.dumps(cards),json.dumps(dealer)))
            self.broadcast(caller.room, f'* {caller.name} takes a blackjack seat ({bet} play points).')
            if total(cards) == 21 or total(dealer) == 21:
                self.finish(caller, caller.room, bet, cards, dealer, natural=True)
            else:
                caller.send(f'BLACKJACK | Your cards: {faces(cards)} ({total(cards)}); dealer shows {faces(dealer[:1])}.')
        elif verb in {'hit', 'stand', 'leave'}:
            if not hand or hand[0] != caller.room:
                caller.send('No blackjack hand here. Use /blackjack join BET.')
                return
            room, bet, raw, hidden = hand
            cards, dealer = json.loads(raw), json.loads(hidden)
            if verb == 'hit':
                cards.append(self.draw())
                with self.db:
                    self.db.execute('UPDATE blackjack SET cards=? WHERE caller=?', (json.dumps(cards),caller.id))
                caller.send(f'BLACKJACK | Your cards: {faces(cards)} ({total(cards)}).')
            if verb != 'hit' or total(cards) >= 21:
                if verb == 'leave':
                    self.finish(caller,room,bet,cards,dealer,forfeit=True)
                else:
                    while total(dealer) < 17:
                        dealer.append(self.draw())
                    self.finish(caller,room,bet,cards,dealer)
        elif verb == 'points':
            caller.send(f'BLACKJACK | {points} play points. No cash value.')
        else:
            caller.send('BLACKJACK | /blackjack join BET /blackjack hit /blackjack stand /blackjack leave /blackjack points')
        self.panel(caller.room)

    def finish(self, caller, room, bet, cards, dealer, natural=False, forfeit=False):
        a,b = total(cards),total(dealer)
        payout = 0 if forfeit or a > 21 else bet if a == b else (bet*5//2 if natural and a == 21 else bet*2) if a > b or b > 21 else 0
        with self.db:
            self.db.execute('UPDATE play_points SET points=points+? WHERE caller=?', (payout,caller.id))
            self.db.execute('DELETE FROM blackjack WHERE caller=?', (caller.id,))
        outcome = 'forfeit' if forfeit else 'win' if payout > bet else 'push' if payout == bet else 'loss'
        self.broadcast(room, f'* BLACKJACK {caller.name}: {outcome}; {faces(cards)} ({a}) vs dealer {faces(dealer)} ({b}). Balance {self.points(caller)} play points.')
        caller.send(f'BLACKJACK | Hand complete: {outcome}. Balance {self.points(caller)} play points.')
