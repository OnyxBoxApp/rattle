# contract_check

It warns about Rattle contracts that say less than they look like they say.

```
python3 contract_check.py PATH [PATH ...]
```

It is one file of Python 3 with nothing to install. It reads the clauses in `.rt` files, and the
`.antt` files in folders called `specs`. It only reads text. It doesn't need the compiler, and it
never changes or runs what it reads.

It exits with 0 if it has nothing to say, 1 if it has warnings, and 2 if it couldn't read a file.
`--json` prints the warnings as JSON, `--only NAME` runs one check, and `--list` lists them.

An example of what it finds:

```rattle
const LIMIT: u8 = 9;

fn top(a: Option<u8>) -> u8
    ensures { elim a.now [ Some LIMIT ↦ result ≡ 1 | _ ↦ ⊤ ] }
```

This looks like a promise about `Some 9`. But `LIMIT` in a pattern is a new variable, so it is a
promise about every `Some`. The compiler accepts it with no warning.

## What it covers

Rattle's `docs/THREAT_MODEL_DETAILS.md` has a section "Contracts that mislead", with 78 rows.
**This covers 18 of the 78**, some of them only in part. Rows are numbered in the order in which
they stand there.

| Row | Check | What it still misses in that row |
|---|---|---|
| 1 | `constant-pattern`, `parameter-pattern`, `constructor-pattern` | A parameter's name that the case goes on to use. In `specs/`, a wrong constructor when no other case shows what is matched. |
| 2 | `constructor-pattern`, `path-pattern` | |
| 3 | `literal-pattern`, `constructor-pattern` | |
| 4 | `literal-pattern`, `path-pattern`, `constructor-pattern`, `glued-pattern` | |
| 5, 56 | `renamed-trait` | It sees only `T-Alias`, where `use a::Trait as Alias` is in the same file. |
| 11 | `module-constant` | |
| 20 | `last-value-too-early` | A `spec`, a field of a field, and a `.new` that is reached through `let`, `elim`, a function or a type alias. |
| 24, 29 | `limits-nothing` | `async` blocks, foreign functions, and methods of an `impl`. |
| 26 | `spec-replaces-mark` | |
| 31, 32 | `cell-equality` | A cell inside another type. It sees only `a ≡ b` where both are a parameter or the result. |
| 42 | `io-without-always` | A `requires io` alone. |
| 65, 75 | `not-a-comment` | A `--` in what is passed to a macro, if it stands in a clause there. |
| 68 | `closure-self` | A captured variable that is shadowed. |
| 71 | `lookalike-letter` | Greek letters that mathematics uses, such as `ρ`, which looks like `p`. |

Each check has a folder in `tests/`, with a small crate `bad` that it has to warn about and one
`honest` that it has to leave alone.

```
python3 tests/run.py         # the checks
python3 tests/break_it.py    # breaks the checker in 21 places, and sees that run.py notices
```

## What it can't see

It has no types and no build. A quiet run means that none of these slips was found. It doesn't mean
that a contract is right, or that it says what you want.

The other 60 rows are left out:

- **Text can't tell the slip from honest use.** This is so for 6, 10, 12, 14, 21, 25, 30, 48 and 69.
  For example, `λ it. ..` may reuse a parameter's name (12), and good contracts do that. So does
  using `^` or `-` (6). A warning at each would be noise.
- **It takes types, or how the compiler resolves a name.** 7, 8, 9, 15, 16, 18, 19, 33, 34, 35, 36,
  47, 52, 53, 54, 55, 57, 58, 59, 60, 61, 62, 63, 66, 67, 70, 72, 73, 74 and 77.
- **It takes an earlier version, a proof or the built program.** 13, 17, 22, 23, 27, 28, 37, 38, 39,
  49, 64, 76 and 78.
- **It is about what the words mean, and not how they are written.** 40, 41, 43, 44, 45, 46, 50
  and 51.

Some of those could be done in part, with more work. They are left out since a check that is often
wrong gets turned off.

## Credit

The community fork Open Rattle got to part of this first. Its pull request 1140 makes the compiler
refuse constants, Rust paths and literals in the pattern of a clause's `elim`. By its own docs it
doesn't do so in files of `specs/`. This checker was written separately, and uses none of its code.
It works beside any compiler, reads `specs/` too, and only warns.

The rows, and the rules of the language that the checks follow, are from Rattle's own
documentation. AnTT has a warning of its own for a variable that is spelled like a constructor. It
knows the types, so where you can see it, trust it over this.
