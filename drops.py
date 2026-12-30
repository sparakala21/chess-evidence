"""Where my big mistakes happen, in games that have evals. usage: python3 drops.py [DB]"""
import math
import sqlite3
import statistics as st
import sys

con = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else "chess.db")
win = lambda cp: 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))  # Lichess formula
games = {}
for gid, url, color, ply, san, cp, clock in con.execute(
        "SELECT g.game_id, url, color, ply, san, eval_cp, clock FROM games g "
        "JOIN positions p USING (source, game_id) ORDER BY g.game_id, ply"):
    games.setdefault((gid, url, color), []).append((ply, san, cp, clock))

buckets, first, worst, n = {}, [], [], 0
for (gid, url, color), rows in games.items():
    if not any(r[2] is not None for r in rows):
        continue
    n += 1
    prev, found = 15, False
    for ply, san, cp, clock in rows:
        mine = (ply % 2 == 1) == (color == "white")
        if mine and cp is not None and prev is not None:
            loss = win(prev) - win(cp) if color == "white" else win(cp) - win(prev)
            move = (ply + 1) // 2
            b = buckets.setdefault(min((move - 1) // 10, 4), [0, 0])
            b[0] += 1
            if loss >= 20:
                b[1] += 1
                worst.append((loss, move, san, clock, f"{url}#{ply}"))
                if not found:
                    first.append(move)
                    found = True
        prev = cp
print(f"{n} games with evals; {len(first)} have a drop of 20+ win% points by me")
if first:
    print("first big drop, median move:", st.median(first))
for k, (moves, bad) in sorted(buckets.items()):
    print(f"moves {k*10+1}-{'end' if k == 4 else k*10+10}: {bad}/{moves} moves = {bad/moves:.1%}")
for loss, move, san, clock, url in sorted(worst, reverse=True)[:5]:
    print(f"-{loss:.0f} move {move} {san} clock {clock:.0f}s {url}")
