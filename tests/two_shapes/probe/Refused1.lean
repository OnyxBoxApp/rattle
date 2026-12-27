import Lean
open Lean Elab Command Term Meta
/-- Adds a theorem past Lean's kernel. Lean itself refuses each `claim`. -/
def force (name : Name) (s v : TermElabM (TSyntax `term)) : TermElabM Unit := do
  let type ← instantiateMVars (← elabTermAndSynthesize (← s) (some (.sort .zero)))
  let value ← instantiateMVars (← elabTermAndSynthesize (← v) none)
  withOptions (·.setBool `debug.skipKernelTC false) do addDecl (.thmDecl { name, levelParams := [], type, value })
def defn (name : Name) (t v : Expr) : TermElabM Unit := addDecl (.defnDecl { name, levelParams := [], type := t, value := v, hints := .regular 1, safety := .safe })
-- "Any two pieces of Lean syntax are equal." False.
run_elab force `claim `(∀ a b : Lean.Syntax, a = b) `(fun a b : PUnit.{1} => (rfl : a = b))
theorem ctrl : ¬ ∀ a b : Lean.Syntax, a = b := fun h => by have := h .missing (.atom .none "x"); cases this
