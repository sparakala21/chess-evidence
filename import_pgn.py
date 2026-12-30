# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""Load a Lichess PGN export into SQLite.

usage: uv run import_pgn.py PGN USERNAME [DB]
"""
import sqlite3
import sys

import chess.pgn

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
  source TEXT, game_id TEXT, url TEXT, played_at TEXT, time_control TEXT,
  color TEXT, my_elo INT, opp_elo INT, score REAL, expected REAL,
  eco TEXT, opening TEXT, family TEXT, termination TEXT, plies INT,
  PRIMARY KEY (source, game_id));
CREATE TABLE IF NOT EXISTS positions (
  source TEXT, game_id TEXT, ply INT, san TEXT, fen TEXT,
  clock REAL, eval_cp INT,  -- after the move; eval is from White's side
  PRIMARY KEY (source, game_id, ply));
CREATE INDEX IF NOT EXISTS positions_fen ON positions (fen);
"""


def main(pgn, user, db="chess.db"):
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    loaded = skipped = 0
    with open(pgn, encoding="utf-8") as f:
        while (g := chess.pgn.read_game(f)) is not None:
            h = g.headers
            names = {"white": h["White"].lower(), "black": h["Black"].lower()}
            color = next((c for c, n in names.items() if n == user.lower()), None)
            result = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(h["Result"])
            if color is None or result is None or g.errors:
                skipped += 1
                print("skipped", h.get("Site"), h["Result"], g.errors, file=sys.stderr)
                continue
            elos = int(h["WhiteElo"]), int(h["BlackElo"])
            me, opp = elos if color == "white" else elos[::-1]
            score = result if color == "white" else 1 - result
            rows = []
            for node in g.mainline():
                ev = node.eval()
                rows.append(("lichess", h["GameId"], node.ply(), node.san(),
                             node.board().fen(), node.clock(),
                             ev.white().score(mate_score=10000) if ev else None))
            opening = h.get("Opening", "?")
            con.execute(
                "INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("lichess", h["GameId"], h["Site"],
                 f'{h["UTCDate"].replace(".", "-")} {h["UTCTime"]}',
                 h["TimeControl"], color, me, opp, score,
                 1 / (1 + 10 ** ((opp - me) / 400)), h.get("ECO"), opening,
                 opening.split(":")[0], h.get("Termination"), len(rows)))
            con.executemany("INSERT OR REPLACE INTO positions VALUES (?,?,?,?,?,?,?)", rows)
            loaded += 1
    con.commit()
    print(f"loaded {loaded}, skipped {skipped}")


if __name__ == "__main__":
    main(*sys.argv[1:])
