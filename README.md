# chess-evidence

An MCP server that answers questions about your own chess games and shows the proof:
every mistake comes with a link to the exact position, the refutation, a better line,
and the rule that matched.

Stockfish finds the mistakes and hand-written rules name them. No LLM is used to build
the data; a model only asks questions through the tools.

## What I found in 797 of my rapid games

- **No opening was clearly costing me points.** Every opening with 20+ games scored within
  the range my rating predicted.
- **It isn't time pressure.** 1,174 of my 1,188 big mistakes came with over 3 minutes left.
  In 10-minute games of 20+ moves, I typically finish with 7 minutes on the clock.
- **My opponents make the same mistakes about as often**: 5.1 big mistakes per 100 moves each.

A "big mistake" is a move that loses 20 or more points of win probability.

## Concepts

| Concept | Under | Rule |
|---|---|---|
| `hung_piece` | material | The reply captures a knight or bigger for a lasting net gain of 2+ |
| `lost_defender` | material | The move stops protecting something, and the reply takes it |
| `fork` | tactic | The reply attacks 2+ vulnerable pieces and then takes one |
| `allowed_mate` | king_safety | The refutation ends in checkmate |
| `allowed_mate_threat` | king_safety | The reply threatens mate in 1 |
| `king_chased` | king_safety | Experimental: 3+ checks with a queen on, no mate |

I chose the first concepts by labeling 30 random mistakes by hand (`notes.md`, `labels.csv`).

## How good are the rules?

Tested on 10,000 Lichess puzzles that weren't used for tuning:

| Rule | Hits with the matching tag | Tagged puzzles found |
|---|---|---|
| `fork` (first reply only) | 91% | 51% |
| `hung_piece` | 44% | 81% |
| `allowed_mate` | 99% | 100% |
| `king_chased` | 42% | 18% |

Things to know:

- **Counts are minimums.** The rules explain about 30% of my big mistakes.
- Lichess's `hangingPiece` tag seems narrower than `hung_piece`, so 44% probably undersells it.
  All 9 hits I sampled from my own games were correct, which is a small sample.
- `allowed_mate` is easy on puzzles because their solutions run all the way to mate.
- `lost_defender` has no matching puzzle tag. It found 2 of my 4 labeled cases, and all 7 of its
  hits that I checked were right.
- Positions get 0.1 seconds of Stockfish each. That pass caught 196 of the 249 big mistakes
  in Lichess's own analysis of the same games.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Stockfish on your `PATH`.

```sh
mkdir -p data
curl -f "https://lichess.org/api/games/user/YOUR_USERNAME?perfType=rapid&rated=true&clocks=true&evals=true&opening=true" -o data/games.pgn

uv run import_pgn.py data/games.pgn YOUR_USERNAME
uv run evaluate.py     # about 13 minutes for 800 games on 6 cores; safe to stop and resume
uv run build.py        # applies the rules
uv run test_server.py
```

Then run `claude` in this folder and approve `chess-evidence`. For another MCP client, the
command is `uv run -q /full/path/to/server.py`.

## Tools

| Tool | What it does |
|---|---|
| `list_concepts` | Concepts with definitions, counts, and reliability |
| `find_mistakes` | Mistakes by concept, color, opening, and year, with proof |
| `get_position` | The board, evaluation, and best line at any point in a game |
| `concept_rate` | Rate per 100 moves, you vs. opponents, with 95% ranges |

`concept_rate` won't give a rate from fewer than 20 games, and it says when the ranges overlap.

## Files

- `detectors.py`: the rules
- `import_pgn.py`, `evaluate.py`, `build.py`: games to database
- `server.py`: the MCP server
- `habits.py`, `openings.py`, `clock.py`: the analysis behind the findings above
- `review_sheet.py`, `drops.py`: sample and summarize mistakes, using Lichess's evaluations
- `test_server.py`, `test_puzzles.py`, `test_rules.py`: tests

To run the puzzle test:

```sh
curl -f -r 0-7999999 https://database.lichess.org/lichess_db_puzzle.csv.zst -o data/puzzle_head.zst
uv run --python 3.14 puzzles.py
uv run test_puzzles.py
```

`test_rules.py` checks my own labels, so it needs my games. Run `lines.py` first.

## License

[MIT](LICENSE)
