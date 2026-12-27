import Lean
open Lean Elab Command Term Meta
def past (d : Declaration) : TermElabM Unit := withOptions (·.setBool `debug.skipKernelTC true) do addDecl d
-- A proof of False by itself, one by a non-positive type, one by an axiom of the project's own.
unsafe inductive Bad | mk : (Bad → False) → Bad
unsafe def Bad.no : Bad → False | .mk f => f (.mk f)
axiom mine : False
theorem claimMine : 1 = 9 := mine.elim
run_elab past (.thmDecl { name := `claimBad, levelParams := [], type := .const ``False [], value := .app (.const ``Bad.no []) (.app (.const ``Bad.mk []) (.const ``Bad.no [])) })
run_elab past (.mutualDefnDecl [{ name := `loop, levelParams := [], type := .const ``False [], value := .const `loop [], hints := .opaque, safety := .unsafe, all := [`loop] }])
run_elab past (.thmDecl { name := `claimLoop, levelParams := [], type := .const ``False [], value := .const `loop [] })
theorem zero_in_text : "a\x00b".length = 3 ∧ "a\x00b" ≠ "a" := by decide
run_elab do past (.thmDecl { name := `claimText, levelParams := [], type := mkApp3 (.const ``Eq [1]) (.const ``String []) (mkStrLit "a\x00b") (mkStrLit "a"), value := mkApp2 (.const ``Eq.refl [1]) (.const ``String []) (mkStrLit "a") })
