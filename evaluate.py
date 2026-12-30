# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""Evaluate every distinct position once. Resumable. usage: uv run evaluate.py [MAX_POSITIONS]"""
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import chess
import chess.engine

WORKERS, SECONDS, BATCH = 6, 0.1, 100
con = sqlite3.connect("chess.db", timeout=60)
# key = FEN without move counters; cp is from White's side; pv is the best line in UCI
con.execute("CREATE TABLE IF NOT EXISTS evals (key TEXT PRIMARY KEY, cp INT, depth INT, pv TEXT)")
have = {k for k, in con.execute("SELECT key FROM evals")}
todo = {}
for fen in [chess.STARTING_FEN] + [f for f, in con.execute("SELECT fen FROM positions")]:
    key = " ".join(fen.split()[:4])
    if key not in have:
        todo.setdefault(key, fen)
todo = list(todo.items())[:int(sys.argv[1]) if len(sys.argv) > 1 else None]


def work(batch):
    out = []
    with chess.engine.SimpleEngine.popen_uci("stockfish") as e:
        for key, fen in batch:
            b = chess.Board(fen)
            if b.is_checkmate():
                out.append((key, -10000 if b.turn else 10000, 0, ""))
            elif b.is_stalemate() or b.is_insufficient_material():
                out.append((key, 0, 0, ""))
            else:
                i = e.analyse(b, chess.engine.Limit(time=SECONDS))
                out.append((key, i["score"].white().score(mate_score=10000), i.get("depth"),
                            " ".join(m.uci() for m in i.get("pv", [])[:8])))
    return out


start, done = time.time(), 0
print(f"{len(have)} already done, {len(todo)} to do", flush=True)
with ThreadPoolExecutor(WORKERS) as ex:
    for f in as_completed([ex.submit(work, todo[i:i + BATCH]) for i in range(0, len(todo), BATCH)]):
        with con:
            con.executemany("INSERT OR REPLACE INTO evals VALUES (?,?,?,?)", f.result())
        done += len(f.result())
        if done % 5000 < BATCH or done == len(todo):
            print(f"{done}/{len(todo)} in {time.time() - start:.0f}s", flush=True)
