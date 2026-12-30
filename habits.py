# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""When and how big mistakes (20+ win% points) happen, me vs. opponents.
Ranges are 95% bootstrap intervals, resampling whole games."""
import math
import random
import sqlite3
from collections import Counter, defaultdict

import chess

from detectors import allowed_fork, allowed_mate, allowed_mate_threat, hung_piece, king_chased, lost_defender

RULES = {"fork": allowed_fork, "lost": lost_defender, "hung": hung_piece, "mate": allowed_mate,
         "threat": allowed_mate_threat, "chased": king_chased}

con = sqlite3.connect("chess.db")
win = lambda cp: 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))
key = lambda fen: " ".join(fen.split()[:4])
evals = {k: (cp, pv) for k, cp, pv in con.execute("SELECT key, cp, pv FROM evals")}
moves, prev, li = [], None, Counter()
for gid, color, year, score, ply, san, fen, clock, lcp in con.execute(
        "SELECT g.game_id, color, substr(played_at,1,4), score, ply, san, fen, clock, eval_cp "
        "FROM games g JOIN positions p USING (source, game_id) ORDER BY g.game_id, ply"):
    last = prev if prev and prev[0] == gid else (gid, chess.STARTING_FEN, 15)
    white = ply % 2 == 1
    sign = 1 if white else -1
    cp, pv = evals[key(fen)]
    loss = (win(evals[key(last[1])][0]) - win(cp)) * sign
    mine = white == (color == "white")
    m = dict(gid=gid, mine=mine, year=int(year), score=score, move=(ply + 1) // 2, ply=ply,
             clock=clock, loss=loss, bad=loss >= 20, **dict.fromkeys(RULES))
    if m["bad"]:
        b = chess.Board(last[1])
        mv = b.parse_san(san)
        reply = [chess.Move.from_uci(x) for x in pv.split()]
        m.update({name: rule(b, mv, reply) for name, rule in RULES.items()})
    if lcp is not None and last[2] is not None:
        li[(win(last[2]) - win(lcp)) * sign >= 20, m["bad"]] += 1
    moves.append(m)
    prev = (gid, fen, lcp)

rng = random.Random(1)


def rate(sel, what="bad"):
    per = defaultdict(lambda: [0, 0])
    for m in sel:
        per[m["gid"]][0] += bool(m[what])
        per[m["gid"]][1] += 1
    g = list(per.values())
    if not g:
        return "none"
    k, n = sum(a for a, _ in g), sum(b for _, b in g)
    bs = sorted(sum(a for a, _ in s) / sum(b for _, b in s)
                for s in (rng.choices(g, k=len(g)) for _ in range(400)))
    return f"{100*k/n:5.2f} [{100*bs[10]:.2f}-{100*bs[389]:.2f}] ({k}/{n}, {len(g)} games)"


me, opp = [m for m in moves if m["mine"]], [m for m in moves if not m["mine"]]
print("vs Lichess evals: both", li[True, True], "Lichess only", li[True, False], "mine only", li[False, True])
print("\nBIG MISTAKES PER 100 MOVES")
for name, f in [("all", lambda m: True)] + [
        (f"moves {a}-{b}", lambda m, a=a, b=b: a <= m["move"] <= b)
        for a, b in ((1, 10), (11, 20), (21, 30), (31, 40), (41, 999))]:
    print(f"{name:14} me {rate(filter(f, me))}\n{'':14} opp {rate(filter(f, opp))}")
print("\nHABITS PER 100 MOVES")
for h in RULES:
    hit = [m for m in me if m[h]]
    games = {m["gid"]: m["score"] for m in hit}
    print(f"{h:5} me {rate(me, h)}\n      opp {rate(opp, h)}")
    print(f"      in {len(games)} games, {sum(s == 0 for s in games.values())} lost; mean cost "
          f"{sum(m['loss'] for m in hit)/max(1, len(hit)):.0f} win% points")
for who, side in (("me", me), ("opp", opp)):
    bad = [m for m in side if m["bad"]]
    print(f"{who}: {sum(any(m[r] for r in RULES) for m in bad)} of {len(bad)} big mistakes have a concept;",
          "hung:", dict(Counter(m["hung"]["how"] for m in bad if m["hung"])))
print("\nERAS (me)")
for name, ys in (("2021-22", (2021, 2022)), ("2026", (2026,))):
    s = [m for m in me if m["year"] in ys]
    for w in ("bad", *RULES):
        print(f"{name:8}{w:5}{rate(s, w)}")
    print(f"{name:8}opp  {rate([m for m in opp if m['year'] in ys])}")
print("\nCLOCK (me, clock after the move)")
for a, b in ((11, 20), (21, 30), (31, 40), (41, 999)):
    for lo, hi, nm in ((0, 60, "<1m"), (60, 180, "1-3m"), (180, 1e9, ">3m")):
        print(f"moves {a}-{b:<4}{nm:5}", rate([m for m in me if a <= m["move"] <= b and lo <= m["clock"] < hi]))
print("share of my big mistakes with >3 min left:", sum(m["bad"] and m["clock"] >= 180 for m in me), "/", sum(m["bad"] for m in me))
