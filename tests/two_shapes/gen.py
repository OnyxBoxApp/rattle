"""Write random, fully defined Rust programs, with floats: python3 gen.py OUT_DIR FIRST_SEED COUNT"""
import pathlib, random, sys
SI=["i8","i16","i32","i64","i128","isize"]; UI=["u8","u16","u32","u64","u128","usize"]; INT=SI+UI; FL=["f32","f64"]; SC=INT+FL+["bool","char"]
BITS={"i8":8,"i16":16,"i32":32,"i64":64,"i128":128,"isize":64,"u8":8,"u16":16,"u32":32,"u64":64,"u128":128,"usize":64}
PRE='''use std::cell::Cell;
thread_local!{static T: Cell<u64> = const { Cell::new(7) };}
fn tr(x:u64){T.set(T.get().wrapping_mul(1099511628211).wrapping_add(x));}
struct D(u32); impl Drop for D{fn drop(&mut self){tr(self.0 as u64 ^ 0xd00d);}}
trait H{fn h(&self)->u64;}
impl H for f32{fn h(&self)->u64{if self.is_nan(){1}else{self.to_bits() as u64}}} impl H for f64{fn h(&self)->u64{if self.is_nan(){1}else{self.to_bits()}}}
impl H for bool{fn h(&self)->u64{*self as u64+2}} impl H for char{fn h(&self)->u64{*self as u64}} impl H for (){fn h(&self)->u64{5}}
macro_rules! hi{($($t:ty)*)=>{$(impl H for $t{fn h(&self)->u64{let x=*self as u128;(x as u64)^((x>>64) as u64).rotate_left(9)}})*}} hi!{i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize}
impl<A:H,B:H> H for (A,B){fn h(&self)->u64{self.0.h().wrapping_mul(33)^self.1.h()}} impl<A:H,B:H,C:H> H for (A,B,C){fn h(&self)->u64{(self.0.h().wrapping_mul(33)^self.1.h()).wrapping_mul(33)^self.2.h()}}
impl<A:H,const N:usize> H for [A;N]{fn h(&self)->u64{self.iter().fold(9,|a,x|a.wrapping_mul(33)^x.h())}} impl<A:H> H for Option<A>{fn h(&self)->u64{match self{Some(x)=>x.h().rotate_left(3)^77,None=>3}}}
fn show<X:H>(n:u32,x:&X){let h=x.h();tr(h);println!("{n} {h:x} {:x}",T.get());}
fn ch(x:u32)->char{char::from_u32(x%0x11_0000).unwrap_or('?')}
'''
class G:
    def __init__(s,seed): s.r=random.Random(seed); s.n=0; s.fns=[]; s.structs=[]; s.enums=[]; s.loops=0
    def v(s,p="v"): s.n+=1; return f"{p}{s.n}"
    def pick(s,*a): return s.r.choice(a)
    def ty(s,d=2):
        k=s.r.random()
        if d==0 or k<.62: return s.r.choice(SC+["f32","f64","i32","u64","u8","i128"])
        if k<.72: return f"({s.ty(d-1)},{s.ty(d-1)})"
        if k<.77: return f"({s.ty(0)},{s.ty(d-1)},{s.ty(0)})"
        if k<.85: return f"[{s.ty(0)};{s.r.randint(1,5)}]"
        if k<.91: return f"Option<{s.ty(d-1)}>"
        pool=[x[0] for x in s.structs+s.enums]
        return s.r.choice(pool) if pool else s.ty(0)
    @staticmethod
    def parts(t):
        out=[];d=0;c=""
        for ch in t[1:-1]:
            if ch in"([<":d+=1
            if ch in")]>":d-=1
            if ch==","and d==0: out.append(c);c=""
            else:c+=ch
        return out+[c]
    def lit(s,t):
        r=s.r
        if t in BITS:
            b=BITS[t]; sg=t[0]=="i"; lo,hi=(-(1<<b-1),(1<<b-1)-1) if sg else (0,(1<<b)-1)
            x=r.choice([0,1,2,3,7,10,lo,hi,hi-1,lo+1,r.randint(lo,hi),r.randint(max(lo,-100),min(hi,100)),(1<<r.randrange(b-1)),min(hi,(1<<r.randrange(b))-1)])
            return f"({x}{t})" if x<0 else f"{x}{t}"
        if t in FL:
            if r.random()<.12: return f"{t}::{r.choice(['MAX','MIN_POSITIVE','INFINITY','NEG_INFINITY','EPSILON','NAN','MIN'])}"
            x=r.choice([0.0,1.0,0.5,1.5,2.5,0.1,3.0,1e10,16777217.0,9007199254740993.0,1e-40,255.5,-0.0,-1.0,-128.5,2147483648.0,9.223372036854775807e18,1.8446744073709552e19,r.uniform(-10,10),r.uniform(-1e6,1e6)]); x=repr(float(x))
            return f"({x}{t})" if x[0]=="-" else f"{x}{t}"
        if t=="bool": return r.choice(["true","false"])
        if t=="char": return r.choice(["'a'","'\\0'","'é'","'\\u{10ffff}'","'\\u{d7ff}'","'\\u{e000}'","'9'"])
    def expr(s,t,env,d=3):
        r=s.r; c=[x for x in env if x[1]==t]
        if c and r.random()<(.75 if d<=0 else .3): return r.choice(c)[0]
        pj=[p for x in env for p in s.proj(x[0],x[1],t,env)] if r.random()<.35 else []
        if pj: return r.choice(pj)
        if d<=0: return s.lit(t) if t in SC else s.build(t,env,0)
        e=lambda u,k=1:s.expr(u,env,d-k)
        k=r.random()
        if k<.06: return f"(if {e('bool')} {{{e(t)}}} else {{{e(t)}}})"
        if k<.10:
            u=r.choice(["i32","u8","i64","char","u128","i8"]); a,b=s.pat(u),s.pat(u); return f"(match {e(u)} {{{a}=>{e(t)},{b} if {e('bool')}=>{e(t)},_=>{e(t)}}})"
        if k<.13:
            v,u=s.v(),s.ty(1); return f"{{let {v}:{u}={e(u)};{s.expr(t,env+[(v,u,0)],d-1)}}}"
        if k<.17 and s.fns:
            f=[f for f in s.fns if f[2]==t]
            if f and not s.loops: f=r.choice(f); return f"{f[0]}({','.join(e(u,2) for u in f[1])})"
        if k<.20:
            v,u=s.v("c"),s.ty(1); return f"(|{v}:{u}|->{t}{{{s.expr(t,env+[(v,u,0)],d-1)}}})({e(u)})"
        if k<.23: return f"{{{e(s.ty(0))}.h();{e(t)}}}"
        if k<.25: return f"gen_pick({e('bool')},{e(t)},{e(t)})"
        if k<.27: return f"std::hint::black_box({e(t)})"
        if k<.29:
            v=s.v("o"); return f"(if let Some({v})={e(f'Option<{t}>')} {{{s.expr(t,env+[(v,t,0)],d-1)}}} else {{{e(t)}}})"
        if t in BITS:
            sg=t[0]=="i"; k=r.randrange(20)
            if k<5: return f"{e(t)}.wrapping_{r.choice(['add','sub','mul'])}({e(t)})"
            if k<7: return f"({e(t)}{r.choice('&|^')}{e(t)})"
            if k==7: return f"(!{e(t)})"
            if k==8: return f"{e(t)}.wrapping_{r.choice(['shl','shr'])}({e('u32')})"
            if k==9: return f"({e(t)}{r.choice(['<<','>>'])}({e(r.choice(UI))}%{BITS[t]}))"
            if k==10: return f"{e(t)}.{r.choice(['checked_div','checked_rem'])}({e(t)}).unwrap_or({e(t)})"
            if k in(11,12,13): return f"({e(r.choice(INT))} as {t})"
            if k in(14,15,16): return f"({e(r.choice(FL))} as {t})"
            if k==17:
                m=r.choice(["rotate_left","saturating_add","saturating_mul","saturating_sub","swap_bytes","reverse_bits","min","max","wrapping_neg","abs_diff_","overflowing_mul"]); a=e(t)
                if m=="rotate_left": return f"{a}.rotate_left({e('u32')})"
                if m in("swap_bytes","reverse_bits","wrapping_neg"): return f"{a}.{m}()"
                if m=="overflowing_mul": return f"{a}.overflowing_mul({e(t)}).0"
                if m=="abs_diff_": return f"({a}.abs_diff({e(t)}) as {t})"
                return f"{a}.{m}({e(t)})"
            if k==18: return f"({e(r.choice(['bool','char'] if t!='u8' else ['bool']))} as {t})" if t!="u8" else f"({e('char')} as u8)"
            if t=="u32": return f"{e(r.choice(INT))}.{r.choice(['count_ones','leading_zeros','trailing_zeros','leading_ones'])}()"
            if t=="u64": return f"{e('f64')}.h()"
            return f"({e(r.choice(INT))}.count_ones() as {t})"
        if t in FL:
            k=r.randrange(17)
            if k<6: return f"({e(t)}{r.choice('+-*/')}{e(t)})"
            if k==6: return f"({e(t)}%{e(t)})"
            if k<11: return f"({e(r.choice(INT))} as {t})"
            if k==11: return f"({e('f32' if t=='f64' else 'f64')} as {t})"
            if k==12: return f"(-{e(t)})"
            if k==13: return f"{e(t)}.{r.choice(['abs','sqrt','floor','ceil','round','trunc','round_ties_even','fract'])}()"
            if k==14: return f"{e(t)}.mul_add({e(t)},{e(t)})"
            if k==15: return f"{e(t)}.copysign({e(t)}.max(-1e30))"  # the sign of a NaN is not fixed
            return f"{t}::from_bits({e('u32' if t=='f32' else 'u64')})"
        if t=="bool":
            k=r.randrange(8); u=r.choice(SC)
            if k<4: return f"({e(u)}{r.choice(['<','<=','>','>=','==','!='])}{e(u)})"
            if k==4: return f"({e(t)}{r.choice(['&&','||','&','|','^'])}{e(t)})"
            if k==5: return f"(!{e(t)})"
            if k==6: u=s.pick("f32","f64"); return f"{e(u)}.is_nan()"
            u=r.choice(INT); return f"matches!({e(u)},{s.pat(u)})"
        if t=="char": return f"ch({e('u32')})" if r.random()<.7 else f"({e('u8')} as char)"
        return s.build(t,env,d)
    def pat(s,u):
        a,b=s.lit(u).strip("()"),s.lit(u).strip("()"); val=lambda x:eval(x.replace("\\u{","\\U").replace("}",""),{}) if False else x
        k=s.r.random()
        if u in BITS and k<.6:
            num=lambda x:int(x[:-len(u)]); a,b=sorted([a,b],key=num)
            return f"{a}..={b}" if k<.4 or a==b else (f"{a}..{b}" if k<.5 else f"{a}.. ")
        return a if u in SC else "_"
    def build(s,t,env,d):
        e=lambda u:s.expr(u,env,d-1)
        if t[0]=="(": return "("+",".join(e(u) for u in s.parts(t))+")"
        if t[0]=="[":
            u,n=t[1:-1].rsplit(";",1); return f"[{e(u)};{n}]" if s.r.random()<.3 else "["+",".join(e(u) for _ in range(int(n)))+"]"
        if t.startswith("Option<"): return f"None::<{t[7:-1]}>" if s.r.random()<.25 else f"Some({e(t[7:-1])})"
        for n,f in s.structs:
            if n==t:
                o=list(f); s.r.shuffle(o); return n+"{"+",".join(f"{a}:{e(u)}" for a,u in o)+"}"
        for n,vs in s.enums:
            if n==t: v,f=s.r.choice(vs); return f"{n}::{v}"+("("+",".join(e(u) for u in f)+")" if f else "")
        raise Exception(t)
    def proj(s,x,t,want,env,d=2):
        """Places inside x of type want."""
        out=[]
        if d==0: return out
        sub=[]
        if t[0]=="(": sub=[(f"{x}.{i}",u) for i,u in enumerate(s.parts(t))]
        elif t[0]=="[":
            u,n=t[1:-1].rsplit(";",1); ix=[v[0] for v in env if v[1]=="usize"]; sub=[(f"{x}[{s.r.choice(ix)+'%'+n if ix and s.r.random()<.7 else s.r.randrange(int(n))}]",u)]
        else: sub=[(f"{x}.{a}",u) for n,f in s.structs if n==t for a,u in f]
        for p,u in sub: out+=[p] if u==want else s.proj(p,u,want,env,d-1)
        return out
    def block(s,env,ds,d,ret,inl):
        """env: (name, type, mutable). ds: names of live D variables that this block may move."""
        r=s.r; env=list(env); ds=set(ds); moved=set(); out=[]
        def use(n): ds.discard(n); moved.add(n)
        for _ in range(r.randint(2,6 if d>1 else 4)):
            k=r.random(); mut=[x for x in env if x[2]]
            if k<.3: t=s.ty(); v=s.v(); m=r.random()<.6; out.append(f"let {'mut ' if m else ''}{v}:{t}={s.expr(t,env)};"); env.append((v,t,m))
            elif k<.42 and mut:
                x=r.choice(mut); t=s.ty(0); ps=[p for u in SC for p in s.proj(x[0],x[1],u,env)]
                if ps and r.random()<.7:
                    for u in r.sample(SC,len(SC)):
                        ps=s.proj(x[0],x[1],u,env)
                        if ps: out.append(f"{r.choice(ps)}={s.expr(u,env)};"); break
                elif x[1] in FL: out.append(f"{x[0]}{r.choice('+-*/')}={s.expr(x[1],env)};")
                elif x[1] in BITS: out.append(f"{x[0]}{r.choice('&|^')}={s.expr(x[1],env)};")
                else: out.append(f"{x[0]}={s.expr(x[1],env)};")
            elif k<.52 and d:
                a,ma=s.block(env,ds,d-1,ret,inl); b,mb=s.block(env,ds,d-1,ret,inl) if r.random()<.6 else ("",set())
                out.append(f"if {s.expr('bool',env)} {{{a}}}"+(f" else {{{b}}}" if b else "")); [use(n) for n in ma|mb]
            elif k<.62 and d and s.loops<2:
                s.loops+=1; i=s.v("i"); u=r.choice(INT); L="'"+s.v("l"); a,_=s.block(env+[(i,u,0)],set(),d-1,ret,L); s.loops-=1; n=r.randint(1,9)
                rng=r.choice([f"0..{n}",f"0..={n}",f"(0..{n}).rev()",f"(1..{n+20}).step_by({r.randint(1,7)})",f"({u}::MAX-{n}..={u}::MAX)"]); out.append(f"{L}:for {i} in {rng} {{let {i}:{u}={i};{a}}}")
            elif k<.67 and d and s.loops<2:
                s.loops+=1; i=s.v("w"); L="'"+s.v("l"); a,_=s.block(env,set(),d-1,ret,L); s.loops-=1; out.append(f"let mut {i}=0u32;{L}:while {i}<{r.randint(1,12)}{'&&'+s.expr('bool',env) if r.random()<.4 else ''} {{{i}+=1;{a}}}")
            elif k<.70 and inl: out.append(f"if {s.expr('bool',env)} {{{r.choice(['break','continue'])} {inl};}}")
            elif k<.73 and ret: out.append(f"if {s.expr('bool',env)} {{return {s.expr(ret,env)};}}")
            elif k<.80: v=s.v("d"); out.append(f"let mut {v}=D({s.expr('u32',env,1)});"); ds.add(v)
            elif k<.86 and ds:
                n=r.choice(sorted(ds)); q=r.randrange(7); v=s.v("d")
                if q==0: out.append(f"drop({n});"); use(n)
                elif q==1: out.append(f"let {v}=Some({n});if let Some(ref z)={v}{{tr(z.0 as u64);}}"); use(n)
                elif q==2: out.append(f"{n}=D({s.expr('u32',env,1)});")
                elif q==3: out.append(f"let mut {v}=({n},D(3));{'let _z='+v+'.0;' if r.random()<.5 else v+'.1=D(4);'}"); use(n)
                elif q==4: out.append(f"let mut {v}=std::mem::replace(&mut {n},D({s.expr('u32',env,1)}));"); ds.add(v)
                elif q==5: out.append(f"let {v}=move||{{tr({n}.0 as u64);}};{v}();"); use(n)
                else: out.append(f"let {v}=vec![{n},D(1),D(2)];"+(f"let {v}=match {v}.into_iter().nth({r.randrange(4)}){{Some(q)=>q,None=>D(99)}};" if r.random()<.6 else "")); use(n)
            elif k<.90 and mut:
                x=r.choice(mut); v=s.v("m"); u=s.ty(0); out.append(f"{{let mut {v}=|a:{u}|{{{x[0]}={s.expr(x[1],[y for y in env if y[0]!=x[0]]+[('a',u,0)],2)};}};{v}({s.expr(u,[y for y in env if y[0]!=x[0]],2)});{v}({s.expr(u,[y for y in env if y[0]!=x[0]],1)});}}")
            elif k<.93 and s.enums:
                n,vs=r.choice(s.enums); t=r.choice(SC); a=[]
                for vn,f in vs:
                    ns=[s.v("e") for _ in f]; a.append(f"{n}::{vn}"+("("+",".join(ns)+")" if f else "")+"=>"+s.expr(t,env+[(x,u,0) for x,u in zip(ns,f)],2))
                v=s.v(); out.append(f"let {v}:{t}=match {s.expr(n,env)} {{{','.join(a)}}};"); env.append((v,t,0))
            elif k<.95 and mut: x=r.choice(mut); u=r.choice(mut); out.append(f"std::mem::swap(&mut {x[0]},&mut {u[0]});" if x[1]==u[1] and x[0]!=u[0] else f"{{let p=&mut {x[0]};*p={s.expr(x[1],[y for y in env if y[0]!=x[0]],2)};}}")
            else: t=s.ty(1); v=s.v(); out.append(f"{{let {v}:{t}={s.expr(t,env)};tr({v}.h());}}")
        return "".join(x+"\n" for x in out), moved
    def program(s):
        o=[PRE]; r=s.r
        for i in range(r.randint(1,3)):
            f=[(f"f{j}",s.ty(1)) for j in range(r.randint(1,6))]; o.append(f"#[derive(Clone,Copy)]{r.choice(['','','#[repr(C)]'])} struct S{i}{{{','.join(a+':'+b for a,b in f)}}} impl H for S{i}{{fn h(&self)->u64{{let mut a=1u64;{''.join(f'a=a.wrapping_mul(33)^self.{x}.h();' for x,_ in f)}a}}}}"); s.structs.append((f"S{i}",f))
        for i in range(r.randint(1,2)):
            vs=[(f"V{j}",[s.ty(1) for _ in range(r.choice([0,1,1,2,3]))]) for j in range(r.randint(1,5))]
            arm=lambda n,f:f"E{i}::{n}"+("("+",".join(f"a{q}" for q in range(len(f)))+")" if f else "")+f"=>{{let mut a={n[1:]}u64;{''.join(f'a=a.wrapping_mul(33)^a{q}.h();' for q in range(len(f)))}a}}"
            o.append(f"#[derive(Clone,Copy)] enum E{i}{{{','.join(n+('('+','.join(f)+')' if f else '') for n,f in vs)}}} impl H for E{i}{{fn h(&self)->u64{{match self{{{','.join(arm(n,f) for n,f in vs)}}}}}}}"); s.enums.append((f"E{i}",vs))
        o.append("fn gen_pick<X:Copy>(c:bool,a:X,b:X)->X{let v=[a,b];v[c as usize]}")
        for i in range(r.randint(5,8)):
            ps=[(s.v("p"),s.ty(1),r.random()<.4) for _ in range(r.randint(1,10))]; ret=s.ty(); body,_=s.block(ps,set(),2,ret,None)
            o.append(f"{r.choice(['','','#[inline(never)] ','#[inline] '])}fn g{i}({','.join(('mut ' if m else '')+a+':'+t for a,t,m in ps)})->{ret}{{\n{body}{s.expr(ret,ps)}\n}}"); s.fns.append((f"g{i}",[p[1] for p in ps],ret))
        o.append("fn main(){let mut s=std::hint::black_box(0x9e3779b97f4a7c15u64);let mut n=move||{s^=s<<13;s^=s>>7;s^=s<<17;s};\nfor k in 0..6u32{let r0=n();let r1=(n() as u128)<<64|n() as u128;let r2=f64::from_bits(n()%(1<<62));let r3=(n()%2000) as f32/8.0-100.0;let r4=n() as i32>>(k*5);let r5=n() as u8;let r6=(n()>>(k*9)) as usize;let r7=n()%2==0;let r8=n() as i64 as f64;")
        env=[("r0","u64",0),("r1","u128",0),("r2","f64",0),("r3","f32",0),("r4","i32",0),("r5","u8",0),("r6","usize",0),("r7","bool",0),("r8","f64",0)]
        for i,(n,ps,_) in enumerate(s.fns): o.append(f"show({i},&{n}({','.join(s.expr(u,env,2) for u in ps)}));")
        return "\n".join(o)+"\n}}\n"
if __name__=="__main__":
    out=pathlib.Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True); a,c=int(sys.argv[2]),int(sys.argv[3])
    for i in range(a,a+c): (out/f"p{i}.rs").write_text(G(i).program())
