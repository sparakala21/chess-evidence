"""Random sample of my big mistakes, to label by hand.
usage: python3 review_sheet.py [OUT] [N] [SEED]   (never overwrites OUT)"""
import csv
import math
import random
import sqlite3
import sys

out = sys.argv[1] if len(sys.argv) > 1 else "review.csv"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1

con = sqlite3.connect("chess.db")
con.create_function("win", 1, lambda cp: None if cp is None else
                    100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp)))))
rows = con.execute("""
WITH p AS (
  SELECT *, LAG(san) OVER w AS prev_san, LEAD(san) OVER w AS reply,
         CASE WHEN ply = 1 THEN 15 ELSE LAG(eval_cp) OVER w END AS prev_cp
  FROM positions WINDOW w AS (PARTITION BY source, game_id ORDER BY ply)),
m AS (
  SELECT url, color, opening, ply, prev_san, san, reply, clock,
         CASE color WHEN 'white' THEN win(prev_cp) ELSE 100 - win(prev_cp) END AS before,
         CASE color WHEN 'white' THEN win(eval_cp) ELSE 100 - win(eval_cp) END AS after
  FROM p JOIN games USING (source, game_id)
  WHERE (ply % 2 = 1) = (color = 'white'))
SELECT * FROM m WHERE before - after >= 20 ORDER BY url, ply""").fetchall()
sample = random.Random(seed).sample(rows, min(n, len(rows)))

with open(out, "x", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["#", "my phrase", "position before my move", "color", "move", "their last move",
                "I played", "their reply", "win% before", "win% after", "clock (s)", "opening"])
    for i, (url, color, opening, ply, prev, san, reply, clock, a, b) in enumerate(sample, 1):
        side = "/black" if color == "black" else ""
        w.writerow([i, "", f"{url}{side}#{ply - 1}", color, (ply + 1) // 2, prev, san, reply,
                    round(a), round(b), round(clock), opening])
print(f"{len(sample)} of {len(rows)} big mistakes -> {out}")
