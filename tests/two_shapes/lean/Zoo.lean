-- Copyright 2026 Onyx Box
-- SPDX-License-Identifier: Apache-2.0

-- Small definitions of many kinds. Quiz.lean asks questions about them, whose answers Lean computes.
universe u v w
noncomputable section
inductive Col | red | green | blue deriving DecidableEq, Repr
inductive Tree (α : Type u) | leaf | node (l : Tree α) (x : α) (r : Tree α) deriving DecidableEq
inductive Rose | mk (n : Nat) (kids : List Rose)
inductive Vec (α : Type u) : Nat → Type u | nil : Vec α 0 | cons {n} (x : α) (t : Vec α n) : Vec α (n+1)
mutual
inductive Ev | zero | step (o : Od)
inductive Od | step (e : Ev)
end
structure Pt where
  x : Nat
  y : Nat
  deriving DecidableEq
structure Pt3 extends Pt where
  z : Nat := 7
  deriving DecidableEq
structure Box (α : Sort u) where
  val : α
structure Pack where
  n : Nat
  f : Fin (n+1) → Nat
  h : f 0 = n
class Shape (α : Type u) where
  area : α → Nat
  sides : Nat
class Big (α : Type u) extends Shape α where
  scale : Nat
  area2 : α → Nat := fun a => scale * area a
instance : Shape Pt := ⟨fun p => p.x * p.y, 4⟩
instance colShape : Big Col where
  area | .red => 1 | .green => 2 | .blue => 5
  sides := 3
  scale := 10
instance {α β} [Shape α] [Shape β] : Shape (α × β) := ⟨fun p => Shape.area p.1 + 2 * Shape.area p.2, Shape.sides α * 100 + Shape.sides β⟩
namespace Tree
variable {α : Type u}
def size : Tree α → Nat | leaf => 0 | node l _ r => l.size + 1 + r.size
def flip : Tree α → Tree α | leaf => leaf | node l x r => node r.flip x l.flip
def toList : Tree α → List α | leaf => [] | node l x r => l.toList ++ x :: r.toList
def insert (t : Tree Nat) (k : Nat) : Tree Nat := match t with
  | leaf => node leaf k leaf
  | node l x r => if k < x then node (insert l k) x r else if x < k then node l x (insert r k) else node l x r
def map {β : Type v} (f : α → β) : Tree α → Tree β | leaf => .leaf | node l x r => .node (l.map f) (f x) (r.map f)
end Tree
def mkTree (l : List Nat) : Tree Nat := l.foldl Tree.insert .leaf
mutual
def Ev.toNat : Ev → Nat | .zero => 0 | .step o => o.toNat + 1
def Od.toNat : Od → Nat | .step e => e.toNat + 1
end
mutual
def Rose.sum : Rose → Nat | .mk n ks => n + Rose.sums ks
def Rose.sums : List Rose → Nat | [] => 0 | k :: ks => k.sum + 2 * Rose.sums ks
end
namespace Vec
def toList {α : Type u} : {n : Nat} → Vec α n → List α | _, nil => [] | _, cons x t => x :: t.toList
def head {α : Type u} {n : Nat} : Vec α (n+1) → α | cons x _ => x
def tail {α : Type u} {n : Nat} : Vec α (n+1) → Vec α n | cons _ t => t
def zip {α : Type u} {β : Type v} : {n : Nat} → Vec α n → Vec β n → Vec (α × β) n | _, nil, nil => nil | _, cons a s, cons b t => cons (a, b) (s.zip t)
end Vec
def classify : Nat → Nat → Nat | 0, _ => 1 | _, 0 => 2 | 1, 1 => 3 | n+2, m => n * 10 + m | 1, m+2 => m
def overlap (a b : Bool) (n : Nat) : Nat := match a, b, n with | true, _, 3 => 1 | _, true, 3 => 2 | _, false, 0 => 3 | false, _, k+1 => k | true, _, k => k + 100 | _, _, _ => 9
def fib : Nat → Nat | 0 => 0 | 1 => 1 | n+2 => fib n + fib (n+1)
def ack : Nat → Nat → Nat | 0 => fun n => n+1 | m+1 => fun n => Nat.rec (motive := fun _ => Nat) (ack m 1) (fun _ r => ack m r) n
def digits (fuel n : Nat) : List Nat := match fuel with | 0 => [] | f+1 => if n < 10 then [n] else digits f (n/10) ++ [n%10]
def collatz : Nat → Nat → Nat | 0, _ => 0 | f+1, n => if n ≤ 1 then 0 else 1 + collatz f (if n % 2 = 0 then n/2 else 3*n+1)
abbrev Mod5 := Quot fun a b : Nat => a % 5 = b % 5
def Mod5.val (q : Mod5) : Nat := Quot.lift (· % 5) (fun _ _ h => h) q
def pmk (n : Nat) (g : Nat → Nat) : Pack := ⟨n, fun i => if i = 0 then n else g i, rfl⟩
def castPt {n m : Nat} (h : n = m) (i : Fin n) : Fin m := h ▸ i
def recEq {α : Type u} {a b : α} (h : a = b) (P : α → Type v) (x : P a) : P b := Eq.rec (motive := fun c _ => P c) x h
def orElse {p q : Prop} [Decidable p] (_ : p ∨ q) (a b : Nat) : Nat := if p then a else b
def sortPick (α : Sort u) (a b : α) (c : Bool) : α := cond (α := Box α) c ⟨a⟩ ⟨b⟩ |>.val
def imp2 (p q : Prop) : Prop := (p → q) ∧ ¬ (q → p)
instance {p q : Prop} [Decidable p] [Decidable q] : Decidable (imp2 p q) := inferInstanceAs (Decidable (_ ∧ _))
@[irreducible] def shutTen : Nat := 10
@[reducible] def openTen : Nat := 10
opaque hidden : Nat
-- Names that may clash once they are written in another language
namespace A
def f (n : Nat) := n + 1
def data := 11
def elim (n : Nat) := n * 2
end A
namespace B
def f (n : Nat) := n + 2
def data := 12
def elim (n : Nat) := n * 3
end B
def A_f (n : Nat) := n + 3
def «A.f» (n : Nat) := n + 4
def «A-f» (n : Nat) := n + 5
def A.f' (n : Nat) := n + 6
def a.F (n : Nat) := n + 8
def A.F (n : Nat) := n + 9
def a.f (n : Nat) := n + 10
def «pub» := 21
def «mod» := 22
def «record» := 23
def «use» := 24
def suc (n : Nat) := n + 50
def ℕ := 51
def zero := 52
def El := 53
def «1» := 54
def «λ» := 55
def x := 56
def «a b» := 57
def «a_b» := 58
def «a\nb» := 59
def A.B.f (n : Nat) := n + 70
def «A.B».f (n : Nat) := n + 71
def A.«B.f» (n : Nat) := n + 72
private def secret := 81
def seeSecret := secret
inductive Le : Nat → Nat → Prop | refl (n) : Le n n | step {n m} : Le n m → Le n (m+1)
def leDec : (n m : Nat) → Decidable (Le n m)
  | n, 0 => if h : n = 0 then isTrue (h ▸ .refl n) else isFalse (fun x => by cases x; exact h rfl)
  | n, m+1 => if h : n = m+1 then isTrue (h ▸ .refl n) else match leDec n m with
    | isTrue p => isTrue (.step p)
    | isFalse q => isFalse (fun x => by cases x with | refl => exact h rfl | step y => exact q y)
instance (n m : Nat) : Decidable (Le n m) := leDec n m
instance : Add Pt := ⟨fun p q => ⟨p.x + q.x, p.y * q.y⟩⟩
instance : OfNat Pt n := ⟨⟨n, n+1⟩⟩
instance : LT Pt := ⟨fun p q => p.x < q.x ∧ ¬ p.y < q.y⟩
instance (p q : Pt) : Decidable (p < q) := inferInstanceAs (Decidable (_ ∧ _))
instance : Coe Pt Nat := ⟨fun p => p.x * 100 + p.y⟩
def shadow (x : Nat) : Nat := let x := x + 1; let y := x * 2; let x := y + x; (fun x => x + y) (x + 1)
def curry3 {α : Type u} {β : Type v} {γ : Type w} (f : α × β → γ) : α → β → γ := fun a b => f (a, b)
def church (n : Nat) : {α : Type} → (α → α) → α → α := fun {α} f x => Nat.rec (motive := fun _ => α) x (fun _ y => f y) n
