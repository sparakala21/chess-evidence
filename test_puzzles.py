# /// script
# requires-python = ">=3.11"
# dependencies = ["chess"]
# ///
"""Score rules on Lichess puzzle themes: tune on the 'dev' half only, report the 'test' half."""
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import chess

from detectors import allowed_fork, allowed_mate, hung_piece, king_chased

KING = {"exposedKing", "kingsideAttack", "queensideAttack"}


def score(rows):
    c = Counter()
    for half, fen, line, themes in rows:
        b, mv = chess.Board(fen), [chess.Move.from_uci(x) for x in line.split()]
        t = set(themes.split())
        for name, hit, tag in (
                ("fork", allowed_fork(b, mv[0], mv[1:]), "fork" in t),
                ("hung piece", hung_piece(b, mv[0], mv[1:]), "hangingPiece" in t),
                ("allowed mate", allowed_mate(b, mv[0], mv[1:]), "mate" in t),
                ("king chased", king_chased(b, mv[0], mv[1:]), "mate" not in t and bool(t & KING))):
            c[half, name, bool(hit), tag] += 1
    return c


if __name__ == "__main__":
    rows = [(("dev", "test")[i % 2], r["FEN"], r["Moves"], r["Themes"])
            for i, r in enumerate(csv.DictReader(open("data/puzzles_sample.csv")))]
    total = Counter()
    with ProcessPoolExecutor(6) as ex:
        for c in ex.map(score, [rows[i::6] for i in range(6)]):
            total.update(c)
    for half in ("dev", "test"):
        for n in ("fork", "hung piece", "allowed mate", "king chased"):
            tp, fp, fn = (total[half, n, *x] for x in ((True, True), (True, False), (False, True)))
            print(f"{half:5}{n:15} precision {tp}/{tp+fp} = {tp/max(1,tp+fp):.0%}  recall {tp}/{tp+fn} = {tp/max(1,tp+fn):.0%}")
