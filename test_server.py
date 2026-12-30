# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4,<3", "chess"]
# ///
"""Start the server the way a client does and check its answers against the database and the board."""
import asyncio
import json
import sqlite3

import chess
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(command="uv", args=["run", "-q", "server.py"])
    async with Client(stdio_client(params)) as c:
        async def call(name, **a):
            r = await c.call_tool(name, a)
            if r.is_error:
                return "ERROR " + r.content[0].text
            s = r.structured_content or json.loads(r.content[0].text)
            return s["result"] if set(s) == {"result"} else s
        print([t.name for t in (await c.list_tools()).tools])
        con = sqlite3.connect("chess.db")
        count = lambda q: con.execute(q).fetchone()[0]
        concepts = await call("list_concepts")
        for x in concepts:
            print(f"  {x['id']:20}{x['parent'] or '-':12}{x['status']:13}{x['mine']} / {x['opponents']}")
        allm = await call("find_mistakes")
        assert allm["total"] == count("SELECT COUNT(*) FROM mistakes_all WHERE who='me'")
        assert all(x["mine"] is not None for x in concepts) and concepts[0]["mine"] == allm["total"]
        king = await call("find_mistakes", concept="king_safety", limit=50)
        assert king["total"] == count("SELECT COUNT(DISTINCT game_id||ply) FROM observations WHERE who='me' AND "
                                      "concept IN ('allowed_mate','allowed_mate_threat','king_chased')")
        for m in king["mistakes"]:   # every citation must replay on a real board
            p = await call("get_position", game_id=m["game_id"], ply=m["ply"] - 1)
            assert p["url"] == m["url"] and p["to_move"] == m["my_color"]
            chess.Board(p["fen"]).push_san(m["played"])
        print("king_safety total", king["total"], "- citations checked:", len(king["mistakes"]))
        hung = await call("find_mistakes", concept="hung_piece", opening="caro-kann", color="black", limit=1)
        print(json.dumps(hung, indent=1))
        for a in (dict(concept="lost_defender"), dict(concept="king_chased"), dict(concept="fork", opening="Van Geet")):
            print(await call("concept_rate", **a))
        for bad in (("find_mistakes", dict(concept="zugzwang")), ("get_position", dict(game_id=king["mistakes"][0]["game_id"], ply=9999))):
            r = await call(bad[0], **bad[1])
            assert isinstance(r, str) and r.startswith("ERROR") and ("hung_piece" in r or "no ply" in r), r
            print(r)
    print("PASS")

asyncio.run(main())
