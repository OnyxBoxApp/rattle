# What we changed

This is a copy of [Anthropic's Rattle](https://github.com/anthropics/rattle) at commit `3237c14`, with fixes by Onyx Box. Anthropic did not make or endorse it. The original warnings still apply: it is not security audited, so please don't use it in production.

## Fixed

In `antt/mathlib/tools`, which checks Lean proofs with AnTT:

- A project with its own version of a well-known name, such as `VAdd`, was given Mathlib's, so its theorem was checked as another one. It is now refused.
- A theorem over `Sort u` was not checked for `Prop`, so one that is false there passed, and nothing said so. It is now checked there too.
- A hand-made `S.recOn` with fewer levels than `S` crashed the translator.
- A true theorem named `axioms` was refused, with a wrong reason.
- A name too long for a file name crashed the report after the check had passed.

The first three were reported by Multi-DAC in [issue 1531](https://github.com/anthropics/rattle/issues/1531). [Open Rattle](https://github.com/openrattleorg/rattle/pull/1388) fixed them first, in a change by mitre88. We wrote ours separately.

The tests are in `antt/mathlib/tools/translate/tests`.

[Test results](TESTS.md).

## Added

- `.github/` builds the compiler from source on GitHub's free machines, in turns that go on from each other.
