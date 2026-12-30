"""Score vs. rating-expected score per opening. usage: python3 openings.py [DB] [MIN_GAMES]"""
import sqlite3
import statistics as st
import sys

db = sys.argv[1] if len(sys.argv) > 1 else "chess.db"
min_games = int(sys.argv[2]) if len(sys.argv) > 2 else 20
groups = {}
for color, family, s, e in sqlite3.connect(db).execute(
        "SELECT color, family, score, expected FROM games"):
    for key in ((color, family), (color, "ALL")):
        groups.setdefault(key, []).append((s, e))

rows = []
for (color, fam), g in groups.items():
    if len(g) < min_games:
        continue
    d = [s - e for s, e in g]
    rows.append((sum(d), color, fam, len(g), st.mean(s for s, _ in g),
                 st.mean(e for _, e in g), st.mean(d), 1.96 * st.stdev(d) / len(d) ** .5))
print(f"{'color':6}{'opening':32}{'n':>4}{'score':>7}{'exp':>7}{'diff':>7}{'+/-95%':>7}{'points':>8}")
for pts, c, f, n, s, e, d, ci in sorted(rows):
    print(f"{c:6}{f[:31]:32}{n:4}{s:7.1%}{e:7.1%}{d:+7.1%}{ci:7.1%}{pts:+8.1f}")
small = sum(len(g) for g in groups.values() if len(g) < min_games)
print(f"{small} games are in openings with fewer than {min_games} games (not shown)")
