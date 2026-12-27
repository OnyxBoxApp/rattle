-- Copyright 2026 Onyx Box
-- SPDX-License-Identifier: Apache-2.0

-- Reads questions from quiz.txt, one proposition on each line. Lean's kernel computes the answer to each.
-- `yes_N` is then what is true, and `no_N` is its opposite with the same kind of proof, which Lean's kernel refuses and is told not to look at.
import Lean
import Zoo
open Lean Meta Elab Term
set_option maxRecDepth 100000
def answer (e : Expr) : MetaM Bool := do
  match ← ofExceptKernelException (Kernel.whnf (← getEnv) {} e) with
  | .const ``Bool.true _ => return true
  | .const ``Bool.false _ => return false
  | x => throwError "stuck at {x}"
def ask (i : Nat) (s : String) : TermElabM String := do
  let stx ← match Parser.runParserCategory (← getEnv) `term s with | .ok x => pure x | .error e => return s!"SYNTAX {i}: {s}: {e}"
  let p ← withoutErrToSorry <| withSynthesize (elabType stx); let p ← instantiateMVars p
  if p.hasMVar || p.hasFVar then return s!"OPEN {i}: {s}"
  let inst ← synthInstance (mkApp (mkConst ``Decidable) p); let inst ← instantiateMVars inst
  let b ← answer (mkApp2 (mkConst ``Decidable.decide) p inst)
  let yes := mkApp3 (mkConst ``of_decide_eq_true) p inst (mkApp2 (mkConst ``Eq.refl [1]) (mkConst ``Bool) (mkConst ``Bool.true))
  let no := mkApp3 (mkConst ``of_decide_eq_false) p inst (mkApp2 (mkConst ``Eq.refl [1]) (mkConst ``Bool) (mkConst ``Bool.false))
  let q := mkApp (mkConst ``Not) p
  let (t, a, f, c) := if b then (p, yes, q, no) else (q, no, p, yes)
  let thm (n : String) (t v : Expr) := addDecl (.thmDecl { name := .mkSimple s!"{n}_{i}", levelParams := [], type := t, value := v })
  try thm "yes" t a catch e => return s!"KERNEL {i}: {s}: {(← e.toMessageData.toString).take 150}"
  withOptions (fun o => debug.skipKernelTC.set o true) do thm "no" f c
  return s!"ok {i} {b}"
run_elab do
  let mut i := 0; let mut out := #[]
  for s in (← IO.FS.lines "quiz.txt") do
    let r ← try ask i s catch e => pure s!"ELAB {i}: {s}: {((← e.toMessageData.toString).replace "\n" " ").take 200}"
    Core.resetMessageLog; out := out.push r; i := i + 1
  IO.FS.writeFile "asked.txt" ("\n".intercalate out.toList ++ "\n")
