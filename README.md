# The 64-Grid Sudoku Sprint

A fast pure-Python Sudoku solver: one program, `main.py`, that solves a
batch of up to 64 standard 9x9 Sudoku grids. Built for the make.fun
bounty
[u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a](https://make.fun/bounty/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a),
where entries are ranked by CPU time among solvers that solve every
hidden grid correctly.

## How to run

```sh
python3 main.py < sample.txt
```

`sample.txt` holds the batch: the first line is `N`, the number of
grids, followed by `N` lines of 81 digits each (`0` = blank). The
solver prints `N` lines of 81 digits, the solved grids in order.

In the make.fun harness the program instead reads the single `*.in`
file in `/input` and writes the solutions to `/output/<id>.out`
(standard input is closed there, so the file paths are used whenever
`/input` holds a case file).

## Sample check

```sh
printf '1\n720084900008030006090060410407903600065078000931200000802000069004690700050020104\n' | python3 main.py
# 726184953148539276593762418487913625265478391931256847872341569314695782659827134
```

## Why it is fast

Three ideas do the work; everything else is keeping them cheap.

1. **Candidate masks, not rescans.** Every empty cell keeps a 9-bit
   candidate mask. Assigning a digit clears it from the candidate
   masks of the cell's 20 peers, so naked singles (a cell left with
   one candidate) cascade through a work queue instead of repeated
   full scans of the grid.
2. **Hidden singles as big integers.** For each digit, the cells it
   can still take are the empty cells outside the peer masks of its
   placements, kept as one 81-bit integer per digit. One AND per
   row/column/box-digit pair then finds every hidden single (a digit
   with one place left in a unit) -- no per-cell loops. The same
   check also spots a dead end early: a digit with nowhere left to
   go in a unit.
3. **MRV branching on small copies.** When no forced move is left,
   depth-first search branches on the empty cell with the fewest
   candidates. The search state is six small lists plus one integer,
   so copying it per branch is cheap, and the solver is fully
   deterministic: the same input always produces the same bytes.

The solver is pure standard library, writes nothing to disk, and
uses no randomness.

## Measured speed

On this machine (CPython 3.12, timings are solve-only unless noted;
the grader runs Python 3.13 and is several times slower, and the
0.75 s per-case cap includes interpreter start-up):

| Batch | Grids | Solve-only | Whole process |
| --- | --- | --- | --- |
| Practice `p1-64-mixed` (like the hidden tests) | 64 | ~60 ms | ~89 ms |
| Practice `p2-40-search` (harder than any hidden test) | 40 | ~179 ms | ~213 ms |
| Stress batch: the 40 search grids plus 24 mixed grids | 64 | ~376 ms | ~342 ms |
| AI Escargot (single famously hard grid) | 1 | ~12 ms | — |

All four public examples reproduce their reference outputs
byte-for-byte, the solver is deterministic (repeated runs give
identical bytes), and edge cases pass: an already-solved grid, input
without a trailing newline, extra blank lines at the end, and N=64
identical grids.

## License

MIT. See [LICENSE](LICENSE).
