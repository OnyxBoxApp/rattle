# What we changed

This is a copy of [Anthropic's Rattle](https://github.com/anthropics/rattle) at commit `3237c14`, with fixes by Onyx Box. Anthropic did not make or endorse it. The original warnings still apply: it is not security audited, so please don't use it in production.

## Fixed

In `antt/mathlib/tools`, which checks Lean proofs with AnTT:

- A project with its own version of a well-known name, such as `VAdd`, was given Mathlib's, so its theorem was checked as another one. It is now refused.
- A theorem over `Sort u` was not checked for `Prop`, so one that is false there passed, and nothing said so. It is now checked there too.
- A hand-made `S.recOn` with fewer levels than `S` crashed the translator.
- A true theorem named `axioms` was refused, with a wrong reason.
- A name too long for a file name crashed the report after the check had passed.
- Lean has a table that says which field a function returns, and it can be given a wrong entry. The translator believed the table over the function, so a false statement about it could pass. An entry now counts only if the function's own value is that field.
- A project's own `UInt16.size`, or the same for 8, 32 or 64 bits, was given Lean's value. It is now refused, or read as its own if it is private.
- A project's private theorem with the name of a lemma that the translator overrides was refused, or stopped the run.

The first three were reported by Multi-DAC in [issue 1531](https://github.com/anthropics/rattle/issues/1531). [Open Rattle](https://github.com/openrattleorg/rattle/pull/1388) fixed them first, in a change by mitre88. We wrote ours separately. The same change by mitre88 also fixed `UInt16.size` first.

The tests are in `antt/mathlib/tools/translate/tests`.

[Test results](TESTS.md).

## Added

- `rattle/tools/contract_check` warns about contracts that say less than they seem to. It covers 18 of the 78 kinds that Rattle's own docs list, some in part. [What it covers, and what it can't see](rattle/tools/contract_check/README.md).
- `.github/` builds the compiler from source on GitHub's free machines, in turns that go on from each other.
