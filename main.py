#!/usr/bin/env python3
"""The 64-Grid Sudoku Sprint -- a fast bitmask Sudoku solver.

Reads a batch of Sudoku grids and writes their solutions, one line of
81 digits per grid.

Grading mode (the make.fun harness): the program reads the single
``*.in`` file in the input dir (``MAKEFUN_INPUT_DIR``, default
``/input``) and writes the solutions to ``<output dir>/<id>.out``
(``MAKEFUN_OUTPUT_DIR``, default ``/output``).  Standard input is
closed and standard output is not read in that mode, so the file
paths are used whenever the input dir holds a case file.

Local mode: with no case file in the input dir, the batch is read from
standard input and the solutions are written to standard output, so
the public sample can be checked with::

    python3 main.py < sample.txt

Method: every empty cell keeps a 9-bit candidate mask.  Assigning a
digit clears it from the candidate masks of the cell's 20 peers, so
naked singles (a cell left with one candidate) cascade through a
work queue instead of repeated full scans.  Hidden singles (a digit
with one place left in a row, column or box) are found with 81-bit
integers: for each digit, the cells it can still take are the empty
cells outside the peer masks of its placements, so one AND per
unit-digit pair finds them all.  When no forced move is left,
depth-first search branches on the empty cell with the fewest
candidates (MRV), working on copies of the small state.  Pure
standard library, deterministic: the same input always produces the
same bytes, and nothing is written to disk.
"""

import os
import sys

FULL = 0x1FF  # nine candidate bits, one per digit 1..9

# Per-cell (row, column, box) indexes, precomputed once.
RC = [(i // 9, i % 9, (i // 27) * 3 + (i % 9) // 3) for i in range(81)]

# The 27 units: 9 rows, 9 columns, 9 boxes; each a tuple of 9 cells.
UNIT_CELLS = (
    [tuple(r * 9 + c for c in range(9)) for r in range(9)]
    + [tuple(r * 9 + c for r in range(9)) for c in range(9)]
    + [
        tuple((br * 3 + dr) * 9 + bc * 3 + dc for dr in range(3) for dc in range(3))
        for br in range(3)
        for bc in range(3)
    ]
)

# UNITS_OF_CELL[i]: the three unit indexes (row, column, box) of cell i.
UNITS_OF_CELL = [(r, 9 + c, 18 + b) for (r, c, b) in RC]

# PEERS[i]: the 20 peers of cell i (same row, column or box).
PEERS = []
for _i in range(81):
    _r, _c, _b = RC[_i]
    _s = set()
    for _j in range(9):
        _s.add(_r * 9 + _j)
        _s.add(_j * 9 + _c)
    _br, _bc = (_r // 3) * 3, (_c // 3) * 3
    for _dr in range(3):
        for _dc in range(3):
            _s.add((_br + _dr) * 9 + _bc + _dc)
    _s.discard(_i)
    PEERS.append(tuple(sorted(_s)))

ALL81 = (1 << 81) - 1  # one bit per cell
BIT = [1 << i for i in range(81)]
# DIGITS_OF_MASK[m]: the digit indexes (0-based) set in a 9-bit mask.
DIGITS_OF_MASK = [
    tuple(d for d in range(9) if (m >> d) & 1) for m in range(1 << 9)
]
# UNIT_MASK[u]: 81-bit mask of the cells in unit u (same order as above).
UNIT_MASK = []
for _cells in UNIT_CELLS:
    _m = 0
    for _cell in _cells:
        _m |= BIT[_cell]
    UNIT_MASK.append(_m)
# PEER_MASK[i]: 81-bit mask of the 20 peers of cell i.
PEER_MASK = []
for _i in range(81):
    _m = 0
    for _p in PEERS[_i]:
        _m |= BIT[_p]
    PEER_MASK.append(_m)


def _find_hidden_singles(filled, peers_of, unit_placed):
    """Find hidden singles from the 81-bit placement masks.

    Returns a list of (cell, digit) pairs, an empty list when there
    is none, or None when some digit has nowhere left to go in some
    unit (a dead end).  ``peers_of[d]`` is the union of the peer
    masks of the cells holding digit d + 1, so the cells that digit
    can still take are the empty cells outside that union.
    """
    poss = [ALL81 & ~filled & ~peers_of[d] for d in range(9)]
    found = []
    for u in range(27):
        um = UNIT_MASK[u]
        if um & ~filled == 0:
            continue  # unit is full, no singles here
        for d in DIGITS_OF_MASK[FULL ^ unit_placed[u]]:
            m = poss[d] & um
            if m == 0:
                if not (unit_placed[u] >> d) & 1:
                    return None  # digit d + 1 has nowhere to go here
                continue
            if m & (m - 1) == 0:  # exactly one place left
                found.append((m.bit_length() - 1, d + 1))
    return found


def _solve(grid, cand, empties, filled, peers_of, unit_placed, queue):
    """Solve in place; ``grid`` is a list of 81 ints, 0 for empty.

    ``cand`` holds a 9-bit candidate mask per cell, ``empties`` the
    empty cell indexes, ``filled`` an 81-bit mask of the filled
    cells, ``peers_of[d]`` the union of the peer masks of the cells
    holding digit d + 1, and ``unit_placed[u]`` a 9-bit mask of the
    digits placed in unit u.  ``queue`` holds cells that just became
    naked singles and still need their peers updated.  Returns True
    when solved, False when this branch is a dead end.

    Hidden singles are searched at most once per node: re-scanning
    after placing the ones just found costs more than the extra
    branches it saves, so the search branches instead.
    """
    scanned = False
    while True:
        # Drain the assignment queue: assigning a cell narrows its
        # peers, which may leave them with exactly one candidate.
        while queue:
            cell = queue.pop()
            if grid[cell]:
                continue
            bit = cand[cell]
            d = bit.bit_length()
            grid[cell] = d
            filled |= BIT[cell]
            peers_of[d - 1] |= PEER_MASK[cell]
            for u in UNITS_OF_CELL[cell]:
                unit_placed[u] |= bit
            empties.remove(cell)
            for p in PEERS[cell]:
                if grid[p] == 0 and (cand[p] & bit):
                    cand[p] &= ~bit
                    if cand[p] == 0:
                        return False
                    if cand[p] & (cand[p] - 1) == 0:
                        queue.append(p)
        if not empties:
            return True
        # No naked single left: look for hidden singles (once per node).
        if scanned:
            break
        scanned = True
        found = _find_hidden_singles(filled, peers_of, unit_placed)
        if found is None:
            return False
        if not found:
            break
        for cell, d in found:
            if grid[cell] == 0:
                bit = 1 << (d - 1)
                if cand[cell] & bit:
                    cand[cell] = bit
                    queue.append(cell)

    # Branch on the empty cell with the fewest candidates (MRV).
    best_cell = -1
    best_cand = 0
    best_count = 10
    for cell in empties:
        n = cand[cell].bit_count()
        if n == 0:
            return False
        if n < best_count:
            best_count = n
            best_cell = cell
            best_cand = cand[cell]
            if n == 2:
                break  # 1s were propagated away, so 2 is the best possible
    cand_bits = best_cand
    while cand_bits:
        bit = cand_bits & -cand_bits
        cand_bits ^= bit
        grid2 = grid[:]
        cand2 = cand[:]
        empties2 = empties[:]
        peers2 = peers_of[:]
        placed2 = unit_placed[:]
        cand2[best_cell] = bit
        if _solve(grid2, cand2, empties2, filled, peers2, placed2, [best_cell]):
            grid[:] = grid2
            return True
    return False


def solve_one(line):
    """Solve one grid given as 81 bytes of ASCII digits.

    Returns the solved grid as 81 bytes of ASCII digits, or None if
    the grid has no solution (the bounty guarantees exactly one).
    """
    grid = [0] * 81
    row = [0] * 9
    col = [0] * 9
    box = [0] * 9
    cand = [0] * 81
    empties = []
    filled = 0
    peers_of = [0] * 9
    unit_placed = [0] * 27
    for i in range(81):
        d = line[i] - 48
        if d:
            bit = 1 << (d - 1)
            r, c, b = RC[i]
            row[r] |= bit
            col[c] |= bit
            box[b] |= bit
            grid[i] = d
            cand[i] = bit
            filled |= BIT[i]
            peers_of[d - 1] |= PEER_MASK[i]
            for u in UNITS_OF_CELL[i]:
                unit_placed[u] |= bit
        else:
            empties.append(i)
    queue = []
    for cell in empties:
        r, c, b = RC[cell]
        cnd = FULL ^ (row[r] | col[c] | box[b])
        if cnd == 0:
            return None
        cand[cell] = cnd
        if cnd & (cnd - 1) == 0:
            queue.append(cell)
    if _solve(grid, cand, empties, filled, peers_of, unit_placed, queue):
        return bytes(48 + d for d in grid)
    return None


def solve_batch(data):
    """Solve a whole batch: first token N, then N lines of 81 digits.

    Returns the N solution lines joined with newlines, with a trailing
    newline.  A grid that somehow has no solution is echoed unchanged
    rather than crashing the batch.
    """
    tokens = data.split()
    if not tokens:
        return b""
    n = int(tokens[0])
    lines = []
    for i in range(1, min(n, len(tokens) - 1) + 1):
        solved = solve_one(tokens[i])
        lines.append(solved if solved is not None else tokens[i])
    return b"\n".join(lines) + b"\n"


def main():
    # Grading mode: a single case file mounted in the input dir
    # (MAKEFUN_INPUT_DIR, default /input); the answer goes to the
    # output dir (MAKEFUN_OUTPUT_DIR, default /output).
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    in_path = None
    try:
        names = os.listdir(in_dir)
    except OSError:
        names = []
    for name in names:
        if name.endswith(".in"):
            in_path = os.path.join(in_dir, name)
            break
    if in_path is not None:
        with open(in_path, "rb") as f:
            data = f.read()
        out = solve_batch(data)
        stem = os.path.basename(in_path)[:-3]
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, stem + ".out"), "wb") as f:
            f.write(out)
        return
    # Local mode: standard input in, standard output out.
    sys.stdout.buffer.write(solve_batch(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
