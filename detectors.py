"""Rules for ontology concepts. Each takes the board before a mistake, the mistake,
and the refutation (list of moves, the opponent's reply first); returns evidence or None."""
import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def val(b, sq):
    p = b.piece_at(sq)
    return VAL[p.piece_type] if p else 0


def exposes(b, m, gain):
    """Does playing m uncover a line onto a bigger, undefended piece of the mover's?"""
    me, after = b.turn, b.copy(stack=False)
    after.push(m)
    for q in chess.SquareSet(after.occupied_co[me]):
        if q != m.to_square and gain < val(after, q) < 100 and not after.attackers(me, q):
            if after.attackers(not me, q) - b.attackers(not me, q):
                return True
    return False


def see(b, sq):
    """Material the side to move wins by capturing on sq (0 if it shouldn't)."""
    caps = sorted((m for m in b.legal_moves if m.to_square == sq and b.piece_at(sq)),
                  key=lambda m: val(b, m.from_square))
    for m in caps:
        gain = val(b, sq)
        if exposes(b, m, gain):
            continue
        after = b.copy(stack=False)
        after.push(m)
        return max(0, gain - see(after, sq))
    return 0


def lost_defender(before, mistake, reply):
    """The reply wins a piece that was safe until my move removed, blocked or pinned its defender."""
    me, after = before.turn, before.copy(stack=False)
    after.push(mistake)
    if not reply:
        return None
    sq = reply[0].to_square
    if sq == mistake.to_square or before.color_at(sq) != me or after.color_at(sq) != me:
        return None
    passed = before.copy(stack=False)
    passed.turn, passed.ep_square = not me, None
    if see(passed, sq) > 0 or see(after, sq) <= 0:
        return None
    lost = before.attackers(me, sq) - after.attackers(me, sq)
    if lost:
        how = "moved" if mistake.from_square in lost else "blocked"
    elif after.attackers(not me, sq) - before.attackers(not me, sq):
        return None  # a new attacker appeared: a different concept
    else:
        how = "pinned"
    return {"piece": chess.square_name(sq), "how": how}


def allowed_fork(before, mistake, reply, first_only=True):
    """The reply attacks 2+ vulnerable pieces at once, and that piece then captures one of them."""
    me, b = before.turn, before.copy(stack=False)
    b.push(mistake)
    for i, m in enumerate(reply):
        b.push(m)
        if i % 2 or (first_only and i):
            continue
        sq = m.to_square
        targets = [t for t in b.attacks(sq) if b.color_at(t) == me and
                   b.piece_type_at(t) != chess.PAWN and
                   (val(b, t) > val(b, sq) or not b.attackers(me, t))]
        if len(targets) >= 2 and i + 2 < len(reply):
            nxt = reply[i + 2]
            if nxt.from_square == sq and nxt.to_square in targets:
                return {"forker": chess.square_name(sq), "targets": [chess.square_name(t) for t in targets]}
    return None


def balance(b, color):
    count = lambda c: sum(VAL[t] * len(b.pieces(t, c)) for t in range(chess.PAWN, chess.KING))
    return count(color) - count(not color)


def hung_piece(before, mistake, reply):
    """The reply simply captures a piece (not a pawn) for a net gain of 2+, and the gain lasts."""
    if not reply:
        return None
    me, after = before.turn, before.copy(stack=False)
    after.push(mistake)
    sq = reply[0].to_square
    if after.color_at(sq) != me or val(after, sq) < 3:
        return None
    # what I just captured counts, so trades aren't hung pieces
    if see(after, sq) - (balance(after, me) - balance(before, me)) < 2:
        return None
    end = after.copy(stack=False)
    for m in reply:
        end.push(m)
    if balance(before, me) - balance(end, me) < 2:
        return None
    if sq == mistake.to_square:
        how = "moved into capture"
    elif lost_defender(before, mistake, reply):
        how = "lost defender"
    else:
        passed = before.copy(stack=False)
        passed.turn, passed.ep_square = not me, None
        how = "left hanging" if see(passed, sq) >= 2 else "newly attacked"
    return {"piece": chess.square_name(sq), "how": how}


def threatens_mate(b):
    """Would the side that just moved have mate in 1 if it could move again?"""
    if b.is_check():
        return False
    n = b.copy(stack=False)
    n.push(chess.Move.null())
    for m in n.legal_moves:
        if n.gives_check(m):
            n.push(m)
            if n.is_checkmate():
                return True
            n.pop()
    return False


def allowed_mate(before, mistake, reply):
    """The refutation ends in checkmate (within the stored line, up to 8 plies)."""
    b = before.copy(stack=False)
    b.push(mistake)
    for m in reply:
        b.push(m)
    return {"mate_in": (len(reply) + 1) // 2} if len(reply) % 2 and b.is_checkmate() else None


def allowed_mate_threat(before, mistake, reply):
    """The reply threatens mate in 1, but I can still avoid it at a cost."""
    if not reply or allowed_mate(before, mistake, reply):
        return None
    b = before.copy(stack=False)
    b.push(mistake)
    b.push(reply[0])
    return {"threat_after": reply[0].uci()} if threatens_mate(b) else None


def king_chased(before, mistake, reply):
    """EXPERIMENTAL: 3+ checks in the refutation with a queen on, without mate or a mate threat."""
    if allowed_mate(before, mistake, reply) or allowed_mate_threat(before, mistake, reply):
        return None
    b = before.copy(stack=False)
    b.push(mistake)
    queen, checks = bool(b.pieces(chess.QUEEN, b.turn)), 0
    for i, m in enumerate(reply):
        b.push(m)
        checks += i % 2 == 0 and b.is_check()
    return {"checks": checks} if queen and checks >= 3 else None
