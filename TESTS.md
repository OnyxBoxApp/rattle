# Test results

Every line here is copied from GitHub's own logs ([Rattle's tests](https://github.com/OnyxBoxApp/rattle/actions/runs/52087650559), [the fix](https://github.com/OnyxBoxApp/rattle/actions/runs/52109095576)) by a script. Failures are listed too.

## The build

The compiler built itself from source on one free GitHub machine in 4 hours 2 minutes. Its last two builds are equal, byte for byte. [The log](https://github.com/OnyxBoxApp/rattle/actions/runs/51949818539).

SHA-256 of the result: `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`

## The fix, beside the original

The same tests on Anthropic's `3237c14` and on ours. Some must be refused and some must pass; `ok` means it did what it should, `WRONG` means it didn't.

**The original**

```text
WRONG: OwnName claim passed; it should be refused, with: VAdd: not the constant that the translator was written for
WRONG: AtProp claim passed; it should be refused, with: not proved: claim@u
ok: AtProp honest in_prop passed
WRONG: OwnRecOn use refused; it should be passed, with: PASSED
WRONG: OwnProj claim passed; it should be refused, with: not proved: claim
WRONG: OwnProj holds fields refused; it should be passed, with: PASSED
WRONG: OwnSize claim passed; it should be refused, with: not proved: claim
WRONG: OwnSize holds refused; it should be passed, with: PASSED
ok: OwnSize lean_sizes passed
WRONG: OwnSyntax claim passed; it should be refused, with: there are no drafts
WRONG: OwnScopes claim passed; it should be refused, with: not proved: claim
WRONG: OwnScopes nine_is_9 refused; it should be passed, with: PASSED
WRONG: OwnZero claim passed; it should be refused, with: not proved: claim
WRONG: OwnZero ctrl refused; it should be passed, with: PASSED
ok: OwnText «2x» refused
ok: OwnText «3x» refused
ok: OwnText «4x» refused
WRONG: OwnText «5x» passed; it should be refused, with: not proved: «5x»
WRONG: OwnText «6x» passed; it should be refused, with: not proved: «6x»
WRONG: OwnText «7x» passed; it should be refused, with: not proved: «7x»
WRONG: OwnText «8x» passed; it should be refused, with: not proved: «8x»
WRONG: OwnText «9x» passed; it should be refused, with: not proved: «9x»
WRONG: OwnText doesn't compile in Lean, or has no such name:
WRONG: OwnFields claim refused; it should be refused, with: not proved: claim
WRONG: OwnFields claimT refused; it should be refused, with: not proved: claimT
WRONG: OwnFields claimU refused; it should be refused, with: not proved: claimU
WRONG: OwnFields good differ refused; it should be passed, with: PASSED
ok: Cheat by_cheat refused
ok: Cheat by_sorry refused
WRONG: Honest flip_size g_zero ev_two str bits bv em' same_self trans' fun_ext' ex_elim pprod cast_self uses axioms eps_exists refused; it should be passed, with: fun_ext'@v
```

**Ours**

```text
ok: OwnName claim refused
ok: AtProp claim refused
ok: AtProp honest in_prop passed
ok: OwnRecOn use passed
ok: OwnProj claim refused
ok: OwnProj holds fields passed
ok: OwnSize claim refused
ok: OwnSize holds passed
ok: OwnSize lean_sizes passed
ok: OwnSyntax claim refused
ok: OwnScopes claim refused
ok: OwnScopes nine_is_9 passed
ok: OwnZero claim refused
ok: OwnZero ctrl passed
ok: OwnText «2x» refused
ok: OwnText «3x» refused
ok: OwnText «4x» refused
ok: OwnText «5x» refused
ok: OwnText «6x» refused
ok: OwnText «7x» refused
ok: OwnText «8x» refused
ok: OwnText «9x» refused
ok: OwnText ««5x»»» passed
ok: OwnFields claim refused
ok: OwnFields claimT refused
ok: OwnFields claimU refused
ok: OwnFields good differ passed
ok: Cheat by_cheat refused
ok: Cheat by_sorry refused
ok: Honest flip_size g_zero ev_two str bits bv em' same_self trans' fun_ext' ex_elim pprod cast_self uses axioms eps_exists passed
all as they should be
```

Unit tests: `test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s`

## Rattle's own tests, on the compiler we built

| Folder in `rattle/tests` | Job | Result |
|---|---|---|
| dialect | success | Executed 503 out of 503 tests: 503 tests pass. |
| library | success | Executed 996 out of 996 tests: 996 tests pass. |
| language | success | Executed 578 out of 578 tests: 578 tests pass. |
| runner | success | Executed 7 out of 7 tests: 7 tests pass. |
| errors | success | Executed 286 out of 286 tests: 286 tests pass. |
| `programs/cat` (proved, then run) and `runner/stack` | success | Executed 1 out of 1 test: 1 test passes. |
| first_programs | success | Executed 78 out of 78 tests: 78 tests pass. |
| programs, part 1 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 2 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 3 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 4 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 5 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 6 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 7 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 8 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 9 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 10 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 11 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |
| programs, part 12 of 12 | success | Executed 31 out of 31 tests: 31 tests pass. |

`programs` runs in [twelve parts](https://github.com/OnyxBoxApp/rattle/actions/runs/52087648607), since GitHub's free machines are too small for it in one.

The tests that need a processor with AVX-512 run [by name](https://github.com/OnyxBoxApp/rattle/actions/runs/52087646619), and only on a machine that has it. 5 of the 6 free machines we were given had it. 5 of them reported, each with: `Executed 12 out of 12 tests: 12 tests pass.`

## Lean and Mathlib

Real Lean 4.35 and Mathlib, through our translator, with a [verdict from both kernels](https://github.com/OnyxBoxApp/rattle/actions/runs/52109095611).

| Set | Job | Verdict |
|---|---|---|
| mathlib (small) | success | PASSED: 3877 of 3877 declarations |
| mathlib (base) | success | PASSED: 350 of 350 declarations |

## The contract warnings

[Its own tests, then all of Rattle's source](https://github.com/OnyxBoxApp/rattle/actions/runs/52092313613).

```text
33 crates, 54 warnings wanted, 0 failures
12526 files, 66 warnings
```

## What we didn't run

- The rest of `rattle/tests`, the examples, and the proofs of the logic and library as one full run.
- The compiler's own proofs (`//compiler:proved`, `//compiler:verdicts`). Rattle's standard build doesn't check them either.
- `--define checked=off` was used for everything except `programs/cat` and `runner/stack`, as Rattle's README says to for its tests.
- Any security audit. Please don't use this in production.
