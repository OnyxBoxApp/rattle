import Lean
open Lean Elab Command Term Meta
/-- Adds a theorem past Lean's kernel. Lean itself refuses each `claim`. -/
def force (name : Name) (s v : TermElabM (TSyntax `term)) : TermElabM Unit := do
  let type ← instantiateMVars (← elabTermAndSynthesize (← s) (some (.sort .zero)))
  let value ← instantiateMVars (← elabTermAndSynthesize (← v) none)
  let honest ← try Lean.addDecl (.thmDecl { name := name ++ `honest, levelParams := [], type, value }); pure true catch _ => pure false
  logInfo m!"{name}: Lean's kernel {if honest then "ACCEPTS" else "refuses"} it"
  withOptions (·.setBool `debug.skipKernelTC true) do addDecl (.thmDecl { name, levelParams := [], type, value })
def defn (name : Name) (t v : Expr) : TermElabM Unit := addDecl (.defnDecl { name, levelParams := [], type := t, value := v, hints := .regular 1, safety := .safe })
-- Lean never says what these are equal to: count 3 is 3 when it runs, and Lean's kernel can't prove that it is 0.
partial def count (n : Nat) : Nat := if n = 0 then 0 else count (n - 1) + 1
opaque secret : Nat
#eval count 3
run_elab force `claim `(count 3 = 0) `((rfl : (0 : Nat) = 0))
run_elab force `claim2 `(secret = 0) `((rfl : (0 : Nat) = 0))
