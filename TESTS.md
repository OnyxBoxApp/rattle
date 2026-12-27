# Test results

Every line here is copied from GitHub's own logs ([Rattle's tests](https://github.com/OnyxBoxApp/rattle/actions/runs/51981767195), [the fix](https://github.com/OnyxBoxApp/rattle/actions/runs/51984993763)) by a script. Failures are listed too.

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
| language | success | Executed 578 out of 578 tests: 578 tests pass. |
| library | success | Executed 996 out of 996 tests: 996 tests pass. |
| first_programs | success | Executed 78 out of 78 tests: 78 tests pass. |
| `programs/cat` (proved, then run) and `runner/stack` | success | Executed 1 out of 1 test: 1 test passes. |
| runner | success | Executed 7 out of 7 tests: 7 tests pass. |
| errors | success | Executed 286 out of 286 tests: 286 tests pass. |
| programs, part 1 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 2 of 12 | success | Executed 33 out of 33 tests: 33 tests pass. |
| programs, part 3 of 12 | success | Executed 33 out of 33 tests: 33 tests pass. |
| programs, part 4 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 5 of 12 | failure | Executed 32 out of 32 tests: 31 tests pass and 1 fails locally. |
| programs, part 6 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 7 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 8 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 9 of 12 | success | Executed 32 out of 32 tests: 32 tests pass. |
| programs, part 10 of 12 | failure | Executed 32 out of 32 tests: 31 tests pass and 1 fails locally. |
| programs, part 11 of 12 | failure | Executed 32 out of 32 tests: 30 tests pass and 2 fail locally. |
| programs, part 12 of 12 | failure | Executed 32 out of 32 tests: 30 tests pass and 2 fail locally. |

`programs` first ran as one job, and GitHub's free machine stopped answering after 80 minutes, so there was no result to report. We ran it again in [twelve parts](https://github.com/OnyxBoxApp/rattle/actions/runs/51992038177).

What didn't pass:

```text
programs, part 5 of 12: //tests/programs/assembly/avx512_copies:avx512_copies.baseline_test FAILED in 0.7s
programs, part 10 of 12: //tests/programs/assembly/avx512:avx512.baseline_test FAILED in 0.8s
programs, part 11 of 12: //tests/programs/assembly/avx512:avx512.o3_crates_test FAILED in 0.7s
programs, part 11 of 12: //tests/programs/assembly/avx512_copies:avx512_copies_test FAILED in 0.7s
programs, part 12 of 12: //tests/programs/assembly/avx512:avx512.o3_test FAILED in 0.6s
programs, part 12 of 12: //tests/programs/assembly/avx512_instructions:avx512_instructions.baseline_test FAILED in 0.7s
```

All 6 stopped with "Illegal instruction". They are built for processors with AVX-512. Rattle tags them `needs_processor` and runs them only by name, since a machine may lack it. GitHub's free machines differ, and our workflow didn't check. We think that is the whole reason, but **we haven't yet seen these pass on a machine that has it**. A [later run](https://github.com/OnyxBoxApp/rattle/actions/runs/51997807465) is green, but it left out these same tests, so it doesn't count. The workflow now checks the processor first and runs them by name.

## What we didn't run

- The rest of `rattle/tests`, the examples, and the proofs of the logic and library as one full run.
- The compiler's own proofs (`//compiler:proved`, `//compiler:verdicts`). Rattle's standard build doesn't check them either.
- `--define checked=off` was used for everything except `programs/cat` and `runner/stack`, as Rattle's README says to for its tests.
- Any security audit. Please don't use this in production.
