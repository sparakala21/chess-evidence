# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""Store Stockfish's refutation of each big mistake. Safe to re-run: skips finished ones."""
import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine

con = sqlite3.connect("chess.db")
con.execute("""CREATE TABLE IF NOT EXISTS mistakes (game_id TEXT, ply INT, fen TEXT, move TEXT,
  loss REAL, reply TEXT, PRIMARY KEY (game_id, ply))""")
win = lambda cp: 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))
have = set(con.execute("SELECT game_id, ply FROM mistakes"))
todo, prev = [], None
for gid, color, ply, san, fen, cp in con.execute(
        "SELECT g.game_id, color, ply, san, fen, eval_cp FROM games g JOIN positions p "
        "USING (source, game_id) ORDER BY g.game_id, ply"):
    last = prev if prev and prev[0] == gid else (gid, chess.STARTING_FEN, 15)
    if (ply % 2 == 1) == (color == "white") and cp is not None and last[2] is not None:
        loss = (win(last[2]) - win(cp)) * (1 if color == "white" else -1)
        if loss >= 20 and (gid, ply) not in have:
            todo.append((gid, ply, last[1], san, loss))
    prev = (gid, fen, cp)


def work(chunk):
    out = []
    with chess.engine.SimpleEngine.popen_uci("stockfish") as e:
        for gid, ply, fen, san, loss in chunk:
            b = chess.Board(fen)
            m = b.push_san(san)
            pv = e.analyse(b, chess.engine.Limit(time=2)).get("pv", [])[:8]
            out.append((gid, ply, fen, m.uci(), loss, " ".join(x.uci() for x in pv)))
    return out


with ThreadPoolExecutor(6) as ex:
    for out in ex.map(work, [todo[i::6] for i in range(6)]):
        con.executemany("INSERT INTO mistakes VALUES (?,?,?,?,?,?)", out)
con.commit()
print("analyzed", len(todo))
