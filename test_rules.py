# /// script
# requires-python = ">=3.14"
# dependencies = ["chess"]
# ///
"""Score the rules against my labels and Lichess puzzle themes."""
import csv
import sqlite3

import chess

from detectors import allowed_fork, lost_defender

U = chess.Move.from_uci


def report(name, tp, fp, fn):
    print(f"{name}: precision {tp}/{tp+fp}, recall {tp}/{tp+fn}")


con = sqlite3.connect("chess.db")
data = {(g, p): (chess.Board(f), U(m), [U(x) for x in r.split()])
        for g, p, f, m, r in con.execute("SELECT game_id, ply, fen, move, reply FROM mistakes")}
labels = {(r["game_id"], int(r["ply"])): r for r in csv.DictReader(open("labels.csv"))}
for rule, group in ((allowed_fork, "fork"), (lost_defender, "lost defender")):
    hits = {k: e for k, v in data.items() if (e := rule(*v))}
    want = {k for k, r in labels.items() if r["group"] == group}
    got = {k for k in hits if k in labels}
    report(f"\n{group} (30 labels)", len(got & want), len(got - want), len(want - got))
    for k in sorted(want | got, key=lambda k: int(labels[k]["note"])):
        print("  note", labels[k]["note"], "OK" if k in want & got else "MISSED" if k in want else
              f"EXTRA (labeled {labels[k]['group']})", hits.get(k, ""))
    print("  unlabeled hits:", len(hits) - len(got), "of", len(data) - len(labels))
    for g, p in sorted(set(hits) - got):
        b, m, r = data[g, p]
        print(f"    https://lichess.org/game/{g}{'' if b.turn else '/black'}#{p-1} {b.san(m)}", hits[g, p])

for first in (True, False):
    tp = fp = fn = n = 0
    for r in csv.DictReader(open("data/puzzles_sample.csv")):
        moves = [U(x) for x in r["Moves"].split()]
        hit = bool(allowed_fork(chess.Board(r["FEN"]), moves[0], moves[1:], first))
        tag = "fork" in r["Themes"].split()
        n += 1; tp += hit and tag; fp += hit and not tag; fn += tag and not hit
    report(f"\nfork, {n} puzzles, {'first reply only' if first else 'anywhere in the line'}", tp, fp, fn)
