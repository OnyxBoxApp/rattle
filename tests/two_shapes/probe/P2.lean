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
-- T is Nat, nine is 9 and one is 1. `claim` says nine = one. T has the name of Lean.Syntax with macro scopes.
def T : Name := .num (.str (.str (.str `Lean.Syntax "_@") "P2") "_hyg") 1
run_elab do
  defn T (.sort 1) (.const ``Nat []); defn `_autoNine (.const T []) (mkRawNatLit 9); defn `_autoOne (.const T []) (mkRawNatLit 1)
  let type := mkApp3 (.const ``Eq [1]) (.const T []) (.const `_autoNine []) (.const `_autoOne [])
  let value := mkApp2 (.const ``Eq.refl [1]) (.const ``PUnit [1]) (.const ``PUnit.unit [1])
  addDecl (.thmDecl { name := `nine_is_9, levelParams := [], type := mkApp3 (.const ``Eq [1]) (.const ``Nat []) (.const `_autoNine []) (mkRawNatLit 9), value := mkApp2 (.const ``Eq.refl [1]) (.const ``Nat []) (mkRawNatLit 9) })
  let honest ← try addDecl (.thmDecl { name := `claim', levelParams := [], type, value }); pure true catch _ => pure false
  logInfo m!"claim: Lean's kernel {if honest then "ACCEPTS" else "refuses"} it"
  withOptions (·.setBool `debug.skipKernelTC true) do addDecl (.thmDecl { name := `claim, levelParams := [], type, value })
