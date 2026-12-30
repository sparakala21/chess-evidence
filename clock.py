"""Time use in 10+0 games, me vs. opponents, and time spent on moves 11-30."""
import math, sqlite3, statistics as st
con = sqlite3.connect("chess.db")
win = lambda cp: 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))
ev = dict(con.execute("SELECT key, cp FROM evals"))
games = {}
for gid, color, score, ply, fen, clock in con.execute(
        "SELECT g.game_id, color, score, ply, fen, clock FROM games g JOIN positions p USING (source, game_id) "
        "WHERE time_control='600+0' ORDER BY g.game_id, ply"):
    games.setdefault(gid, (color, score, []))[2].append((ply, clock, ev[" ".join(fen.split()[:4])]))
end, spent = {True: [], False: []}, {True: [], False: []}
lost, more = [], 0
for color, score, r in games.values():
    if len(r) < 40:
        continue
    fin = {}
    for ply, clock, cp in r:
        fin[(ply % 2 == 1) == (color == "white")] = clock
    for k in fin: end[k].append(fin[k])
    more += fin[True] > fin[False]
    if score == 0: lost.append(fin[True])
    for (_, _, a), (ply, c, b), before in zip(r[1:], r[2:], r):
        if 21 <= ply <= 60:
            w = ply % 2 == 1
            spent[w == (color == "white")].append((before[1] - c, (win(a) - win(b)) * (1 if w else -1) >= 20))
print("10+0 games of 20+ moves:", len(end[True]))
for k, n in ((True, "me"), (False, "opp")):
    s = spent[k]
    print(n, "median clock left at end", st.median(end[k]), "| moves 11-30: median", st.median(x for x, _ in s), "s, mean", round(st.mean(x for x, _ in s), 1))
    for lo, hi in ((-9, 3), (3, 8), (8, 20), (20, 999)):
        q = [bad for x, bad in s if lo <= x < hi]
        print(f"   spent {max(lo,0)}-{hi}s: {len(q)} moves, {100*sum(q)/len(q):.1f}% big mistakes")
    print("   median time on big mistakes", st.median(x for x, bad in s if bad))
print("my median clock left in losses", st.median(lost), "of", len(lost), "| I had more time left in", more, "games")
