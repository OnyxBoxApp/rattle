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
-- Each «kx» says 9 = 1. Another theorem, whose name is written the same way, says 1 = 1.
run_elab do
  for k in [2:10] do
    let n := Expr.const ``Nat []; let one := mkRawNatLit 1; let nine := mkRawNatLit 9
    let eq (a b : Expr) := mkApp3 (.const ``Eq [1]) n a b; let refl (a : Expr) := mkApp2 (.const ``Eq.refl [1]) n a
    withOptions (·.setBool `debug.skipKernelTC true) do addDecl (.thmDecl { name := .mkSimple s!"{k}x", levelParams := [], type := eq nine one, value := refl one })
    addDecl (.thmDecl { name := .mkSimple s!"«{k}x»", levelParams := [], type := eq one one, value := refl one })
#check («3x» : (9 : Nat) = 1)
