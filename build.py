# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""Rebuild the ontology tables (concepts, mistakes_all, observations) from positions + evals."""
import json
import math
import sqlite3

import chess

import detectors as d

VERSION = "1"
# id, parent, status, definition, rule
CONCEPTS = [
    ("mistake", None, "group", "A move that loses 20+ win-probability points", None),
    ("material", "mistake", "group", "Loses material directly", None),
    ("hung_piece", "material", "usable", "The reply captures a knight or bigger for a lasting net gain of 2+", d.hung_piece),
    ("lost_defender", "material", "usable", "The move stops protecting something, and the reply takes it", d.lost_defender),
    ("tactic", "mistake", "group", "Allows a tactical pattern", None),
    ("fork", "tactic", "usable", "The reply attacks 2+ vulnerable pieces and then takes one", d.allowed_fork),
    ("king_safety", "mistake", "group", "Allows an attack on the king", None),
    ("allowed_mate", "king_safety", "usable", "The refutation ends in checkmate", d.allowed_mate),
    ("allowed_mate_threat", "king_safety", "usable", "The reply threatens mate in 1", d.allowed_mate_threat),
    ("king_chased", "king_safety", "experimental", "3+ checks with a queen on, no mate; a rough guess", d.king_chased),
]
win = lambda cp: 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, cp))))
key = lambda fen: " ".join(fen.split()[:4])

con = sqlite3.connect("chess.db")
evals = {k: (cp, pv) for k, cp, pv in con.execute("SELECT key, cp, pv FROM evals")}
mistakes, obs, prev = [], [], None
for gid, color, ply, san, fen, clock in con.execute(
        "SELECT g.game_id, color, ply, san, fen, clock FROM games g JOIN positions p "
        "USING (source, game_id) ORDER BY g.game_id, ply").fetchall():
    before_fen = prev[1] if prev and prev[0] == gid else chess.STARTING_FEN
    prev = (gid, fen)
    white = ply % 2 == 1
    pct = lambda f: win(evals[key(f)][0]) if white else 100 - win(evals[key(f)][0])
    a, z = pct(before_fen), pct(fen)
    if a - z < 20:
        continue
    b = chess.Board(before_fen)
    m = b.parse_san(san)
    reply = [chess.Move.from_uci(x) for x in evals[key(fen)][1].split()]
    best = [chess.Move.from_uci(x) for x in evals[key(before_fen)][1].split()]
    after = b.copy(stack=False)
    after.push(m)
    who = "me" if white == (color == "white") else "opponent"
    mistakes.append((gid, ply, who, (ply + 1) // 2, san, before_fen, round(a, 1), round(z, 1), clock,
                     after.variation_san(reply), b.variation_san(best)))
    for cid, _, _, _, rule in CONCEPTS:
        if rule and (e := rule(b, m, reply)):
            obs.append((cid, gid, ply, who, json.dumps(e), VERSION))
with con:
    con.executescript("""
    DROP TABLE IF EXISTS concepts; DROP TABLE IF EXISTS mistakes_all; DROP TABLE IF EXISTS observations;
    CREATE TABLE concepts (id TEXT PRIMARY KEY, parent TEXT, status TEXT, definition TEXT);
    CREATE TABLE mistakes_all (game_id TEXT, ply INT, who TEXT, move INT, played TEXT, fen TEXT,
      win_before REAL, win_after REAL, clock REAL, refutation TEXT, best_line TEXT, PRIMARY KEY (game_id, ply));
    CREATE TABLE observations (concept TEXT, game_id TEXT, ply INT, who TEXT, evidence TEXT,
      rules_version TEXT, PRIMARY KEY (concept, game_id, ply));""")
    con.executemany("INSERT INTO concepts VALUES (?,?,?,?)", [c[:4] for c in CONCEPTS])
    con.executemany("INSERT INTO mistakes_all VALUES (?,?,?,?,?,?,?,?,?,?,?)", mistakes)
    con.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?)", obs)
print(len(mistakes), "mistakes,", len(obs), "observations")
