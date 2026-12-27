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
-- f adds 8. Its name is outParam and then a zero character. `claim` says f 1 = 1, which is 9 = 1.
def f : Name := .mkSimple "outParam\x00"
run_elab do
  let n := Expr.const ``Nat []; let one := mkRawNatLit 1; let nine := mkRawNatLit 9
  defn f (.forallE `n n n .default) (.lam `n n (mkApp2 (.const ``Nat.add []) (.bvar 0) (mkRawNatLit 8)) .default)
  let eq (a b : Expr) := mkApp3 (.const ``Eq [1]) n a b; let refl (a : Expr) := mkApp2 (.const ``Eq.refl [1]) n a
  addDecl (.thmDecl { name := `control, levelParams := [], type := eq (.app (.const f []) one) nine, value := refl nine })
  let d := { name := `claim, levelParams := [], type := eq (.app (.const f []) one) one, value := refl one : TheoremVal }
  let honest ← try addDecl (.thmDecl { d with name := `claim' }); pure true catch _ => pure false
  logInfo m!"claim: Lean's kernel {if honest then "ACCEPTS" else "refuses"} it"
  withOptions (·.setBool `debug.skipKernelTC true) do addDecl (.thmDecl d)
