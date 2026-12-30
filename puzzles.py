"""Unpack a sample of data/puzzle_head.zst (the start of Lichess's puzzle file)."""
from compression import zstd
raw, out = open("data/puzzle_head.zst", "rb").read(), b""
while raw and out.count(b"\n") <= 20000:
    d = zstd.ZstdDecompressor()   # the file is many frames back to back
    out += d.decompress(raw)
    raw = d.unused_data if d.eof else b""
lines = out.decode("utf-8", "ignore").split("\n")[:-1][:20001]
open("data/puzzles_sample.csv", "w").write("\n".join(lines) + "\n")
print(len(lines) - 1, "puzzles;", lines[0])
