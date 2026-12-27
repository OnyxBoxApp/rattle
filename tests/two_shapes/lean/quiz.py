"""Write closed, decidable Lean propositions, one on each line: python3 quiz.py SEED COUNT"""
import random, sys
r=random.Random(int(sys.argv[1])); N=[0]
def nm(p): 
    N[0]+=1; return r.choice([f"{p}{N[0]}","x","n","a","suc","f"]) if r.random()<.25 else f"{p}{N[0]}"
TY=["Nat","Bool","Int","Col","Pt","Pt3","Option Nat","List Nat","Nat × Bool","Fin 3","Fin 5","Tree Nat","UInt8","BitVec 6","Char","Nat ⊕ Bool","List (Nat × Bool)","String"]
def lit(t):
    c=r.choice
    if t=="Nat": return str(c([0,1,2,3,4,5,7,10,12,31,100,255,2**32,2**64+3]) if r.random()<.12 else r.randrange(9))
    if t=="Bool": return c(["true","false"])
    if t=="Int": return f"({r.randint(-9,9)} : Int)"
    if t=="Col": return c(["Col.red","Col.green","Col.blue"])
    if t=="Pt": return c([f"(⟨{r.randrange(5)}, {r.randrange(5)}⟩ : Pt)",f"({r.randrange(6)} : Pt)"])
    if t=="Pt3": return f"({{ x := {r.randrange(4)}, y := {r.randrange(4)}{c(['',f', z := {r.randrange(9)}'])} }} : Pt3)"
    if t=="Option Nat": return c(["(none : Option Nat)",f"some {r.randrange(5)}"])
    if t.startswith("List"): 
        u=t[5:].strip("()"); return "(["+", ".join(lit(u) for _ in range(r.randrange(4)))+f"] : {t})"
    if t=="Nat × Bool": return f"({r.randrange(6)}, {lit('Bool')})"
    if t.startswith("Fin"): return f"({r.randrange(int(t[4:]))} : {t})"
    if t=="Tree Nat": return f"mkTree {lit('List Nat')}"
    if t=="UInt8": return f"({r.randrange(256)} : UInt8)"
    if t=="BitVec 6": return f"{r.randrange(64)}#6"
    if t=="Char": return c(["'a'","'z'","'é'","'0'"])
    if t=="Nat ⊕ Bool": return c([f"(Sum.inl {r.randrange(4)} : Nat ⊕ Bool)",f"(Sum.inr {lit('Bool')} : Nat ⊕ Bool)"])
    if t=="String": return c(['""','"a"','"ab"','"é"','"ba"'])
def ex(t,env,d):
    s=ex0(t,env,d); return s if s.isalnum() else f'({s})'
def ex0(t,env,d):
    c=r.choice; vs=[v for v,u in dict(env).items() if u==t]
    if vs and r.random()<.45: return c(vs)
    if d<=0: return f"({lit(t)})"
    e=lambda u,k=1:ex(u,env,d-k)
    k=r.random()
    if k<.07: return f"(if {pr(env,d-1)} then {e(t)} else {e(t)})"
    if k<.12: v=nm("l"); u=c(TY[:9]); return f"(let {v} : {u} := {e(u)}; {ex(t,env+[(v,u)],d-1)})"
    if k<.16: v=nm("b"); u=c(TY[:9]); return f"((fun {v} : {u} => {ex(t,env+[(v,u)],d-1)}) {e(u)})"
    if k<.19: v=nm("p"); return f"(match {e('Option Nat')} with | none => {e(t)} | some {v} => {ex(t,env+[(v,'Nat')],d-1)})"
    if k<.22: v,w=nm("q"),nm("q"); return f"(match {e('List Nat')} with | [] => {e(t)} | [{v}] => {ex(t,env+[(v,'Nat')],d-1)} | {v} :: _ :: _ => {ex(t,env+[(v,'Nat')],d-1)})"
    if k<.24: return f"(match {e('Col')} with | .green => {e(t)} | _ => {e(t)})"
    if k<.26: return f"sortPick {('('+t+')')} {e(t)} {e(t)} {e('Bool')}"
    if k<.275: return f"(recEq (rfl : {lit('Nat')} = {lit('Nat')}) (fun _ => {t}) {e(t)})" if False else f"(id {e(t)})"
    if k<.29: return f"(Box.mk {e(t)}).val"
    if t=="Nat":
        o=[lambda:f"({e(t)} {c(['+','-','*','/','%'])} {e(t)})",lambda:f"({e(t)} {c(['+','-','*','/','%'])} {e(t)})",lambda:f"({e(t)} {c(['&&&','|||','^^^'])} {e(t)})",lambda:f"({e(t)} >>> {r.randrange(4)})",lambda:f"({e(t)} <<< {r.randrange(5)})",lambda:f"({e(t)} ^ {r.randrange(4)})",
         lambda:f"Nat.gcd {e(t)} {e(t)}",lambda:f"Nat.log2 {e(t)}",lambda:f"max {e(t)} {e(t)}",lambda:f"min {e(t)} {e(t)}",lambda:f"Nat.succ {e(t)}",lambda:f"Nat.pred {e(t)}",lambda:f"Nat.lcm {e(t)} {e(t)}",
         lambda:f"({e('List Nat')}).{c(['length','sum','head!','getLast!'][:2])}",lambda:f"({e('List Nat')}).foldl (fun a b => a * 2 + b) {e(t)}",lambda:f"({e('List Nat')}).foldr (fun a b => a - b) {e(t)}",lambda:f"({e('List Nat')}).getD {e(t,2)} {e(t)}",lambda:f"({e('Option Nat')}).getD {e(t)}",
         lambda:f"({e('Tree Nat')}).size",lambda:f"({e('Pt')}).{c(['x','y'])}",lambda:f"({e('Pt3')}).{c(['x','y','z','toPt.y'])}",lambda:f"({e('Nat × Bool')}).1",lambda:f"({e('Fin 5')}).val",lambda:f"({e('Fin 3')} : Fin 3).toNat",lambda:f"({e('Bool')}).toNat",lambda:f"({e('Int')}).{c(['natAbs','toNat'])}",lambda:f"({e('UInt8')}).toNat",lambda:f"({e('BitVec 6')}).toNat",lambda:f"({e('Char')}).toNat",
         lambda:f"classify {e(t)} {e(t)}",lambda:f"overlap {e('Bool')} {e('Bool')} {e(t)}",lambda:f"fib {r.randrange(12)}",lambda:f"ack {r.randrange(3)} {r.randrange(4)}",lambda:f"collatz 20 {r.randrange(9)}",lambda:f"shadow {e(t)}",lambda:f"Shape.area {e(c(['Pt','Col']))}",lambda:f"Shape.area ({e('Pt')}, {e('Col')})",lambda:f"Big.area2 {e('Col')}",lambda:f"Shape.sides ({c(['Pt','Col','Pt × Col'])})",
         lambda:f"{c(['A.f','B.f','A_f','«A.f»','«A-f»','A.f'+chr(39),'a.F','A.F','a.f','A.B.f','«A.B».f','A.«B.f»','A.elim','B.elim','_root_.suc'])} {e(t)}",lambda:c(['A.data','B.data','«pub»','«mod»','«record»','«use»','ℕ','_root_.zero','El','«1»','«λ»','_root_.x','«a b»','«a_b»','seeSecret','openTen']),
         lambda:f"(Quot.mk _ {e(t)} : Mod5).val",lambda:f"(pmk {e(t,2)} fun i => i + {e(t)}).f {r.randrange(3) and 0}",lambda:f"(Ev.step (.step (.step (.step .zero)))).toNat",lambda:f"(Rose.mk {e(t)} [.mk {e(t)} [], .mk {e(t)} [.mk 1 []]]).sum",lambda:f"(Vec.cons {e(t)} (.cons {e(t)} .nil)).tail.head",lambda:f"((Vec.cons {e(t)} .nil).zip (.cons {e('Bool')} .nil)).head.1",lambda:f"church {r.randrange(4)} (· * 3) {e(t)}",lambda:f"curry3 (fun p : Nat × Nat => p.1 - p.2) {e(t)} {e(t)}",lambda:f"({e('Pt')} : Nat)",lambda:f"({e('String')}).length",
         lambda:f"(match {e('Nat ⊕ Bool')} with | .inl n => n + 1 | .inr b => b.toNat)",lambda:f"Nat.rec (motive := fun _ => Nat) {e(t)} (fun k ih => ih * 2 + k) {r.randrange(4)}",lambda:f"(castPt (rfl : 5 = 2 + 3) {e('Fin 5')}).val"]
        return c(o)()
    if t=="Bool": return c([lambda:f"decide ({pr(env,d-1)})",lambda:f"({e(t)} {c(['&&','||','^^','=='])} {e(t)})",lambda:f"!{e(t)}",lambda:f"({e('List Nat')}).{c(['isEmpty','contains '+e('Nat')])}",lambda:f"({e('Nat')} == {e('Nat')})",lambda:f"({e('Option Nat')}).isSome",lambda:f"({e('Nat × Bool')}).2",lambda:f"Nat.testBit {e('Nat')} {r.randrange(5)}",lambda:f"({e('List Nat')}).all fun q => q < {e('Nat')}",lambda:f"({e('BitVec 6')}).{c(['msb','getLsbD 2'])}"])()
    if t=="Int": return c([lambda:f"({e(t)} {c(['+','-','*','/','%'])} {e(t)})",lambda:f"(-{e(t)})",lambda:f"(({e('Nat')} : Nat) : Int)",lambda:f"Int.{c(['tdiv','tmod','fdiv','fmod','bmod'][:4])} {e(t)} {e(t)}",lambda:f"Int.negSucc {e('Nat')}",lambda:f"({e('BitVec 6')}).toInt",lambda:f"({e(t)}).sign",lambda:f"Int.subNatNat {e('Nat')} {e('Nat')}",lambda:f"({e(t)} >>> 1)",lambda:f"({e(t)} ^ 3)"])()
    if t=="Pt": return c([lambda:f"({e(t)} + {e(t)})",lambda:f"({e('Pt3')}).toPt",lambda:f"{{ {e(t)} with y := {e('Nat')} }}",lambda:f"Pt.mk {e('Nat')} {e('Nat')}"])()
    if t=="Pt3": return c([lambda:f"{{ {e(t)} with {c(['x','y','z'])} := {e('Nat')} }}",lambda:f"Pt3.mk {e('Pt')} {e('Nat')}"])()
    if t=="Option Nat": return c([lambda:f"({e('List Nat')}).{c(['head?','getLast?','max?'][:2])}",lambda:f"({e(t)}).map (· + {e('Nat')})",lambda:f"(({e(t)}).bind fun q => if q = {e('Nat')} then none else some (q+1))",lambda:f"({e('List Nat')})[{e('Nat')}]?",lambda:f"({e('List Nat')}).find? (· > {e('Nat')})",lambda:f"({e(t)} <|> {e(t)})"])()
    if t=="List Nat": return c([lambda:f"({e(t)} ++ {e(t)})",lambda:f"({e('Nat')} :: {e(t)})",lambda:f"({e(t)}).{c(['reverse','tail','dropLast','eraseDups'][:3])}",lambda:f"({e(t)}).map (fun q => q {c('+*-')} {e('Nat')})",lambda:f"({e(t)}).filter (fun q => q {c(['<','≤','≠'])} {e('Nat')})",lambda:f"({e(t)}).{c(['take','drop'])} {e('Nat')}",lambda:f"List.range {r.randrange(5)}",lambda:f"({e('Tree Nat')}).toList",lambda:f"digits 5 {r.randrange(9999)}",lambda:f"({e(t)}).insertIdx {r.randrange(3)} {e('Nat')}",lambda:f"(({e('List (Nat × Bool)')}).map Prod.fst)",lambda:f"({e(t)}).erase {e('Nat')}"])()
    if t=="Tree Nat": return c([lambda:f"({e(t)}).flip",lambda:f"({e(t)}).insert {e('Nat')}",lambda:f"({e(t)}).map (· / 2)",lambda:f"Tree.node {e(t)} {e('Nat')} {e(t)}"])()
    if t=="Nat × Bool": return c([lambda:f"({e('Nat')}, {e('Bool')})",lambda:f"({e(t)}).map (· + 1) not"])()
    if t.startswith("Fin"): return c([lambda:f"({e(t)} {c(['+','-','*','/','%'])} {e(t)})",lambda:f"Fin.rev {e(t)}",lambda:f"(Fin.ofNat {t[4:]} {e('Nat')})"])()
    if t=="UInt8": return c([lambda:f"({e(t)} {c(['+','-','*','/','%','&&&','|||','^^^','<<<','>>>'])} {e(t)})",lambda:f"({e('Nat')}).toUInt8",lambda:f"(~~~{e(t)})"])()
    if t=="BitVec 6": return c([lambda:f"({e(t)} {c(['+','-','*','/','%','&&&','|||','^^^'])} {e(t)})",lambda:f"({e(t)} {c(['<<<','>>>'])} {r.randrange(7)})",lambda:f"(~~~{e(t)})",lambda:f"({e(t)}).{c(['sshiftRight 2','rotateLeft 2','reverse','sdiv '+e(t),'srem '+e(t),'smod '+e(t)])}",lambda:f"BitVec.ofNat 6 {e('Nat')}",lambda:f"(BitVec.extractLsb' 1 3 {e(t)} ++ BitVec.extractLsb' 2 3 {e(t)})"])()
    if t=="Nat ⊕ Bool": return c([lambda:f"(Sum.inl {e('Nat')} : Nat ⊕ Bool)",lambda:f"(Sum.inr {e('Bool')} : Nat ⊕ Bool)"])()
    if t=="List (Nat × Bool)": return f"({e('List Nat')}).map (fun q => (q, decide (q < {e('Nat')})))"
    if t=="String": return f"({e(t)} ++ {e(t)})"
    return f"({lit(t)})"
def pr(env,d):
    c=r.choice; p=lambda:pr(env,d-1); e=lambda u:ex(u,env,d-1)
    if d>0 and r.random()<.55:
        k=r.random()
        if k<.4: return f"({p()} {c(['∧','∨','→','↔'])} {p()})"
        if k<.5: return f"¬ ({p()})"
        if k<.72: v=nm("i"); t=c(["Fin 2","Fin 3","Bool","Fin 4"]); return f"({c(['∀','∃'])} {v} : {t}, {pr(env+[(v,t)],d-1)})"
        if k<.78: v=nm("m"); return f"(∀ {v} < {r.randrange(4)}, {pr(env+[(v,'Nat')],d-1)})"
        if k<.83: v=nm("m"); return f"({c(['∀','∃'])} {v} ∈ {e('List Nat')}, {pr(env+[(v,'Nat')],d-1)})"
        if k<.87: return f"(if {p()} then {p()} else {p()})"
        if k<.90: v=nm("l"); return f"(let {v} := {e('Nat')}; {pr(env+[(v,'Nat')],d-1)})"
        if k<.93: return f"imp2 {pr(env,d-1) if False else '('+p()+')'} ({p()})"
        if k<.95: return f"(({p()}) = ({p()}))" if False else f"(({p()}) ≠ False ∨ {p()})" if False else f"Xor' {0}" if False else f"(({p()}) ∧ True)"
        if k<.98: return f"dite ({p()}) (fun _ => {p()}) (fun _ => {p()})"
        return f"(match {e('Option Nat')} with | none => True | some _ => False)" if False else f"({e('Bool')} = true)"
    k=r.random()
    if k<.5: t=c(TY); return f"({e(t)} {c(['=','=','≠'])} {e(t)})"
    if k<.75: t=c(["Nat","Nat","Int","Fin 5","UInt8","BitVec 6","Pt","Char"]); return f"({e(t)} < {e(t)})" if t=="Pt" or r.random()<.5 else f"({e(t)} {c(['≤','≥','>'])} {e(t)})"
    if k<.8: return f"({r.randrange(1,5)} ∣ {e('Nat')})"
    if k<.86: return f"({e('Nat')} ∈ {e('List Nat')})"
    if k<.9: return f"Le {r.randrange(4)} {r.randrange(5)}"
    if k<.93: return f"({e('List Nat')} <+: {e('List Nat')})"
    if k<.96: return c(["True","False"])
    return f"({e('Bool')} : Bool)" if False else f"({e('Bool')} = {e('Bool')})"
for _ in range(int(sys.argv[2])): print(pr([],r.choice([1,2,3,3,4])))
