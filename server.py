# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4,<3", "chess"]
# ///
"""MCP server: answers about my rapid games, each backed by exact positions. Read-only."""
import json
import random
import sqlite3
from pathlib import Path
from typing import Literal

import chess
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

DB = Path(__file__).with_name("chess.db")
MIN_GAMES = 20
mcp = MCPServer("chess-evidence", instructions=(
    "Facts about one player's Lichess rapid games ('me' is the player). Always cite the url for "
    "claims about a game. Do not add chess analysis the tools did not return. Concept counts are "
    "minimums: the rules miss cases, and most mistakes match no concept. Say so when a result has "
    "a 'warning', and never call a difference real when the ranges overlap."))
Who = Literal["me", "opponent"]
Color = Literal["white", "black"]
TREE = """WITH RECURSIVE tree(id) AS (SELECT id FROM concepts WHERE id = :concept
  UNION SELECT c.id FROM concepts c JOIN tree ON c.parent = tree.id) """


def rows(sql, args):
    con = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def check(concept):
    ids = [r["id"] for r in rows("SELECT id FROM concepts", {})]
    if concept not in ids:
        raise ToolError(f"Unknown concept {concept!r}. Use one of: {', '.join(ids)}")


def link(url, color, ply):
    return f"{url}{'/black' if color == 'black' else ''}#{ply}"


FILTER = """ (:color IS NULL OR g.color = :color)
  AND (:opening IS NULL OR instr(lower(g.opening), lower(:opening)) > 0)
  AND (:y1 IS NULL OR CAST(substr(g.played_at, 1, 4) AS INT) >= :y1)
  AND (:y2 IS NULL OR CAST(substr(g.played_at, 1, 4) AS INT) <= :y2) """


@mcp.tool()
def list_concepts() -> list[dict]:
    """The ontology: every concept with its parent, definition, reliability status and counts."""
    out = rows("SELECT * FROM concepts ORDER BY rowid", {})
    for c in out:   # distinct mistakes, so one matching two children counts once
        for who, name in (("me", "mine"), ("opponent", "opponents")):
            c[name] = rows(TREE + """SELECT COUNT(*) AS n FROM mistakes_all m WHERE m.who = :who AND
                (:concept = 'mistake' OR EXISTS (SELECT 1 FROM observations o WHERE o.game_id = m.game_id
                 AND o.ply = m.ply AND o.concept IN (SELECT id FROM tree)))""",
                           {"concept": c["id"], "who": who})[0]["n"]
    return out


@mcp.tool()
def find_mistakes(concept: str = "mistake", who: Who = "me", color: Color | None = None,
                  opening: str | None = None, year_from: int | None = None, year_to: int | None = None,
                  lost_games_only: bool = False, limit: int = 10) -> dict:
    """Find big mistakes with proof: link, move, refutation, better line and the rule that matched.
    A parent concept includes its children; 'mistake' includes ones no rule explains.
    color is the player's color. Sorted by cost, largest first."""
    check(concept)
    args = dict(concept=concept, who=who, color=color, opening=opening, y1=year_from, y2=year_to,
                lost=lost_games_only)
    found = rows(TREE + f"""SELECT m.*, g.url, g.color, g.opening, g.score, g.played_at,
          (SELECT json_group_object(o.concept, json(o.evidence)) FROM observations o
           WHERE o.game_id = m.game_id AND o.ply = m.ply) AS concepts
        FROM mistakes_all m JOIN games g USING (game_id)
        WHERE m.who = :who AND {FILTER} AND (NOT :lost OR g.score = 0)
          AND (:concept = 'mistake' OR EXISTS (SELECT 1 FROM observations o
               WHERE o.game_id = m.game_id AND o.ply = m.ply AND o.concept IN (SELECT id FROM tree)))
        ORDER BY m.win_before - m.win_after DESC, m.game_id, m.ply""", args)
    shown = found[:max(1, min(limit, 50))]
    return {"total": len(found), "shown": len(shown), "mistakes": [{
        "url": link(r["url"], r["color"], r["ply"] - 1), "game_id": r["game_id"], "ply": r["ply"],
        "date": r["played_at"][:10], "opening": r["opening"], "my_color": r["color"],
        "my_result": {1: "won", 0: "lost"}.get(r["score"], "drew"), "move_number": r["move"],
        "played": r["played"], "win_pct_before": r["win_before"], "win_pct_after": r["win_after"],
        "clock_seconds": r["clock"], "refutation": r["refutation"], "better_line": r["best_line"],
        "concepts": json.loads(r["concepts"])} for r in shown]}


@mcp.tool()
def get_position(game_id: str, ply: int) -> dict:
    """The exact position after a given ply (0 is the start), with the engine evaluation and best line."""
    g = rows("SELECT url, color, opening FROM games WHERE game_id = :g", {"g": game_id})
    if not g:
        raise ToolError(f"No game {game_id!r}")
    p = rows("SELECT san, fen, clock FROM positions WHERE game_id = :g AND ply = :p", {"g": game_id, "p": ply})
    if not p and ply != 0:
        raise ToolError(f"Game {game_id} has no ply {ply}")
    p = p[0] if p else {"san": None, "fen": chess.STARTING_FEN, "clock": None}
    b = chess.Board(p["fen"])
    e = rows("SELECT cp, pv FROM evals WHERE key = :k", {"k": " ".join(p["fen"].split()[:4])})[0]
    return {"url": link(g[0]["url"], g[0]["color"], ply), "opening": g[0]["opening"], "my_color": g[0]["color"],
            "last_move": p["san"], "to_move": "white" if b.turn else "black", "fen": p["fen"], "board": str(b),
            "eval_centipawns_white": e["cp"], "clock_seconds": p["clock"],
            "best_line": b.variation_san([chess.Move.from_uci(m) for m in e["pv"].split()])}


@mcp.tool()
def concept_rate(concept: str = "mistake", color: Color | None = None, opening: str | None = None,
                 year_from: int | None = None, year_to: int | None = None) -> dict:
    """How often a concept happens per 100 moves, for me and for my opponents in the same games,
    with 95% ranges. Use this for comparisons instead of counting find_mistakes results."""
    check(concept)
    args = dict(concept=concept, color=color, opening=opening, y1=year_from, y2=year_to)
    out = {"concept": concept, "warning": None}
    for who in ("me", "opponent"):
        games = rows(TREE + f"""SELECT
              (SELECT COUNT(*) FROM positions p WHERE p.game_id = g.game_id
                AND ((p.ply % 2 = 1) = (g.color = 'white')) = (:who = 'me')) AS n,
              (SELECT COUNT(*) FROM mistakes_all m WHERE m.game_id = g.game_id AND m.who = :who
                AND (:concept = 'mistake' OR EXISTS (SELECT 1 FROM observations o WHERE o.game_id = m.game_id
                     AND o.ply = m.ply AND o.concept IN (SELECT id FROM tree)))) AS k
            FROM games g WHERE {FILTER}""", {**args, "who": who})
        k, n = sum(g["k"] for g in games), sum(g["n"] for g in games)
        out["games"] = len(games)
        out[who] = {"count": k, "moves": n}
        if len(games) < MIN_GAMES or not n:
            out["warning"] = f"Only {len(games)} games: not enough to give a rate (minimum {MIN_GAMES})."
            continue
        rng, bs = random.Random(1), []
        for _ in range(400):
            s = rng.choices(games, k=len(games))
            bs.append(100 * sum(g["k"] for g in s) / max(1, sum(g["n"] for g in s)))
        bs.sort()
        out[who] |= {"per_100_moves": round(100 * k / n, 2), "range_95": [round(bs[10], 2), round(bs[389], 2)]}
    if not out["warning"]:
        a, b = out["me"]["range_95"], out["opponent"]["range_95"]
        out["ranges_overlap"] = a[0] <= b[1] and b[0] <= a[1]
        if rows("SELECT 1 FROM concepts WHERE id = :c AND status = 'experimental'", {"c": concept}):
            out["warning"] = "This rule is experimental and often wrong. Don't draw conclusions from it."
    return out


if __name__ == "__main__":
    mcp.run()
