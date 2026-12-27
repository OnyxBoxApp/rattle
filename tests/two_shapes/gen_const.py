# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0
"""Random `const fn`s, each run by the compiler and again when the program runs: python3 gen_const.py OUT FIRST_SEED COUNT"""
import random, sys, pathlib
I = {"u8":8,"i8":8,"u16":16,"i16":16,"u32":32,"i32":32,"u64":64,"i64":64,"u128":128,"i128":128,"usize":64,"isize":64}
SC = [*I,"bool","char","f32","f64"]
class G:
    def __init__(s, seed): s.r = random.Random(seed); s.k = 0; s.fs = []
    def v(s, p="v"): s.k += 1; return f"{p}{s.k}"
    def lit(s, t):
        r = s.r
        if t in I:
            b, sg = I[t], t[0] == "i"; lo, hi = (-(1<<b-1), (1<<b-1)-1) if sg else (0, (1<<b)-1)
            x = r.choice([0,1,2,3,7,10,lo,hi,hi-1,lo+1,r.randint(lo,hi),r.randint(lo,hi),1<<r.randrange(b-1),(1<<r.randrange(b-1))-1]); x = max(lo, min(hi, x))
            return f"({x}{t})" if x < 0 else f"{x}{t}"
        if t == "bool": return r.choice(["true","false"])
        if t == "char": return r.choice(["'a'","'\\0'","'é'","'\\u{10ffff}'","'9'","'\\u{e000}'"])
        if t == "f64": return r.choice(["0.0f64","(-0.0f64)","1.5f64","(-2.25f64)","0.1f64","1e300f64","5e-324f64","f64::INFINITY","f64::NEG_INFINITY","f64::MAX","f64::MIN_POSITIVE","f64::EPSILON","9007199254740993.0f64","4294967296.0f64","0.3333333333333333f64"])
        if t == "f32": return r.choice(["0.0f32","(-0.0f32)","1.5f32","(-2.25f32)","0.1f32","1e38f32","1e-45f32","f32::INFINITY","f32::MAX","f32::MIN_POSITIVE","16777217.0f32","2147483648.0f32"])
        if t == "S": return f"(S{{a:{s.lit('u8')},b:{s.lit('i64')},c:{s.lit('f32')},d:[{s.lit('i16')},{s.lit('i16')},{s.lit('i16')}]}})"
        if t == "E": return r.choice(["E::X",f"E::Y({s.lit('u32')},{s.lit('i8')})",f"(E::Z{{q:{s.lit('i128')}}})"])
        if t == "Option<u32>": return r.choice(["None::<u32>",f"Some({s.lit('u32')})"])
        if t == "(u8,i64)": return f"({s.lit('u8')},{s.lit('i64')})"
        if t == "[u32;4]": return "["+",".join(s.lit("u32") for _ in range(4))+"]"
        if t == "&str": return r.choice(['"abc"','"é€𝄞"','""','"hello world"'])
        raise Exception(t)
    def e(s, t, env, d):
        r = s.r; c = r.choice; vs = [n for n, u, _ in env if u == t]
        if vs and r.random() < .4: return c(vs)
        if d <= 0: return s.lit(t)
        e = lambda u: s.e(u, env, d-1); k = r.random()
        if k < .1: return f"(if {e('bool')} {{{e(t)}}} else {{{e(t)}}})"
        if k < .14: u = c(["u8","i32","char","u64"]); a, b = sorted([s.lit(u), s.lit(u)]); return f"(match {e(u)} {{{a}=>{e(t)},{'' if a==b else b+'=>'+e(t)+','}_=>{e(t)}}})"
        if k < .18: q, w = s.v("q"), s.v("q"); return f"(match {e('E')} {{E::X=>{e(t)},E::Y({q},_)=>{s.e(t,env+[(q,'u32',0)],d-1)},E::Z{{q:{w}}}=>{s.e(t,env+[(w,'i128',0)],d-1)}}})"
        if k < .22: q = s.v("q"); return f"(if let Some({q})={e('Option<u32>')} {{{s.e(t,env+[(q,'u32',0)],d-1)}}} else {{{e(t)}}})"
        if k < .27: q = s.v("q"); u = c(SC); return f"{{let {q}:{u}={e(u)};{s.e(t,env+[(q,u,0)],d-1)}}}"
        fs = [f for f in s.fs if f[2] == t]
        if k < .36 and fs: f = c(fs); return f"{f[0]}({','.join(e(u) for u in f[1])})"
        if t in I:
            b, sg = I[t], t[0] == "i"
            o = [lambda: f"{e(t)}.wrapping_{c(['add','sub','mul'])}({e(t)})", lambda: f"({e(t)}{c('&|^')}{e(t)})", lambda: f"(!{e(t)})", lambda: f"({e(t)}{c(['<<','>>'])}({e(c(['u32','u8','u64']))}%{b}))", lambda: f"({e(c([*I]))} as {t})", lambda: f"({e(c([*I,'f32','f64']))} as {t})", lambda: f"({e(c(['bool','char']) if t!='i8' else 'bool')} as {'u32 as ' if 0 else ''}{t})" if True else "",
                 lambda: f"{e(t)}.rotate_{c(['left','right'])}({e('u32')}%{b})", lambda: f"{e(t)}.{c(['swap_bytes','reverse_bits','to_be','to_le'])}()", lambda: f"{e(t)}.saturating_{c(['add','sub','mul'])}({e(t)})", lambda: f"({e(t)}.{c(['overflowing_add','overflowing_sub','overflowing_mul'])}({e(t)}).0)",
                 lambda: f"(match {e(t)}.checked_{c(['add','sub','mul','div','rem','div_euclid','rem_euclid'])}({e(t)}) {{Some(x)=>x,None=>{e(t)}}})", lambda: f"(match {e(t)}.checked_{c(['shl','shr'])}({e('u32')}) {{Some(x)=>x,None=>{e(t)}}})", lambda: f"{e(t)}.wrapping_{c(['shl','shr'])}({e('u32')})", lambda: f"{e(t)}.wrapping_{c(['div','rem'])}({e(t)}|1)", lambda: f"({e(t)}.wrapping_pow({e('u32')}%9))"]
            if t == "u32": o += [lambda: f"{e(c([*I]))}.{c(['count_ones','count_zeros','leading_zeros','trailing_zeros','leading_ones','trailing_ones'])}()", lambda: f"({e('char')} as u32)", lambda: f"nn32({e('f32')}).to_bits()", lambda: f"{e('[u32;4]')}[({e('usize')}%4) as usize]"]
            if t == "u64": o += [lambda: f"nn64({e('f64')}).to_bits()", lambda: f"u64::from_le_bytes({e('i64')}.to_be_bytes())"]*2
            if t == "usize": o += [lambda: f"{e('&str')}.len()", lambda: "size_of::<S>()"]
            if t == "u8": o += [lambda: f"{e('S')}.a", lambda: f"{e('(u8,i64)')}.0", lambda: f"{e('u128')}.to_le_bytes()[{e('usize')}%16]"]
            if t == "i64": o += [lambda: f"{e('S')}.b", lambda: f"{e('(u8,i64)')}.1", lambda: f"i64::from_be_bytes({e('u64')}.to_ne_bytes())"]
            if t == "i16": o += [lambda: f"{e('S')}.d[{e('usize')}%3]"]*2
            if sg: o += [lambda: f"{e(t)}.{c(['wrapping_neg','wrapping_abs','signum'])}()", lambda: f"({e('u'+t[1:])}.cast_signed())"]
            else: o += [lambda: f"{e('i'+t[1:])}.unsigned_abs()", lambda: f"{e(t)}.abs_diff({e(t)})", lambda: f"({e(t)}|1).ilog2() as {t}", lambda: f"{e(t)}.isqrt()"]
            return f"({c(o)()})"
        if t == "bool": 
            u = c(SC); return c([lambda: f"({e(u)}{c(['<','<=','>','>=','==','!='])}{e(u)})", lambda: f"({e(t)}{c(['&&','||','^','&','|'])}{e(t)})", lambda: f"(!{e(t)})", lambda: f"{e('i32')}.overflowing_{c(['add','mul','sub'])}({e('i32')}).1", lambda: f"{e(c(['f32','f64']))}.is_{c(['nan','finite','infinite','sign_negative' if 0 else 'normal'])}()", lambda: f"{e('i128')}.overflowing_mul({e('i128')}).1"])()
        if t == "char": return f"(match char::from_u32({e('u32')}%1200000) {{Some(x)=>x,None=>{s.lit(t)}}})"
        if t in ("f32","f64"):
            return c([lambda: f"({e(t)}{c('+-*/%')}{e(t)})", lambda: f"({e(t)}{c('+-*/')}{e(t)})", lambda: f"(-{e(t)})", lambda: f"({e(c([*I]))} as {t})", lambda: f"({e('f64' if t=='f32' else 'f32')} as {t})", lambda: f"nn{t[1:]}({e(t)}).{c(['abs','recip'])}()", lambda: f"nn{t[1:]}({e(t)}).{c(['max','min'])}(nn{t[1:]}({e(t)})+0.0)", lambda: f"nn{t[1:]}({t}::from_bits({e('u32' if t=='f32' else 'u64')}))"] )()
        if t == "S": return c([lambda: f"(S{{a:{e('u8')},..{e(t)}}})", lambda: f"(S{{b:{e('i64')},a:{e('u8')},d:[{e('i16')};3],c:{e('f32')}}})"])()
        if t == "E": return c([lambda: f"E::Y({e('u32')},{e('i8')})", lambda: f"(E::Z{{q:{e('i128')}}})"])()
        if t == "Option<u32>": return c([lambda: f"Some({e('u32')})", lambda: f"{e('u32')}.checked_add({e('u32')})", lambda: f"{e('u32')}.checked_next_power_of_two()"])()
        if t == "(u8,i64)": return f"({e('u8')},{e('i64')})"
        if t == "[u32;4]": return c([lambda: f"[{e('u32')};4]", lambda: "["+",".join(e("u32") for _ in range(4))+"]"])()
        return s.lit(t)
    def body(s, env, d, n):
        r = s.r; out = []; env = list(env)
        for _ in range(n):
            k = r.random(); ms = [x for x in env if x[2]]
            if k < .4 or not ms: t = r.choice(SC+["S","E","[u32;4]","Option<u32>","(u8,i64)","&str"]); v = s.v(); out.append(f"let mut {v}:{t}={s.e(t,env,d)};"); env.append((v,t,1))
            elif k < .65:
                n_, t, _ = r.choice(ms)
                if t == "S" and r.random() < .6: f, u = r.choice([("a","u8"),("b","i64"),("c","f32"),(f"d[{s.e('usize',env,1)}%3]","i16")]); out.append(f"{{let z={s.e(u,env,d)};{n_}.{f}=z;}}")
                elif t == "[u32;4]" and r.random() < .7: out.append(f"{{let z={s.e('u32',env,d)};{n_}[{s.e('usize',env,1)}%4]=z;}}")
                else: out.append(f"{{let z={s.e(t,env,d)};{r.choice(['%s=z;'%n_, 'let p=&mut %s;*p=z;'%n_])}}}")
            elif k < .8 and d > 0: w = s.v("w"); out.append(f"let mut {w}=0u32;while {w}<{r.randint(1,6)} {{{w}+=1;{s.body(env+[(w,'u32',0)],d-1,2)}{'if '+s.e('bool',env,1)+' {break;}' if r.random()<.4 else ''}}}")
            elif d > 0: out.append(f"if {s.e('bool',env,d)} {{{s.body(env,d-1,2)}}} else {{{s.body(env,d-1,1)}}}")
        s.last = env; return "".join(out)
    def program(s):
        o = ["use std::hint::black_box as bb;\n#[derive(Clone,Copy,Debug)] struct S{a:u8,b:i64,c:f32,d:[i16;3]}\n#[derive(Clone,Copy,Debug)] enum E{X,Y(u32,i8),Z{q:i128}}\nconst fn nn32(x:f32)->f32{if x.is_nan(){1.0}else{x}} const fn nn64(x:f64)->f64{if x.is_nan(){1.0}else{x}}"]; calls = []
        for i in range(s.r.randint(4,8)):
            a = [s.r.choice(SC+["S","E","[u32;4]","Option<u32>","(u8,i64)","&str"]) for _ in range(s.r.randint(1,4))]; t = s.r.choice([*I]*2+["bool","char","f32","f64","S","E","[u32;4]","Option<u32>"]); env = [(s.v("p"),u,0) for u in a]
            b = s.body(env, 3, s.r.randint(2,6)); x = s.e(t, s.last, 3)
            if t in ("f32","f64"): x = f"nn{t[1:]}({x})"
            o.append(f"const fn f{i}({','.join(f'{n}:{u}' for n,u,_ in env)})->{t}{{{b}{x}}}"); s.fs.append((f"f{i}",a,t)); s.rec = 0
            for j in range(3):
                v = [s.lit(u) for u in a]; sh = lambda z: f"{z}.to_bits()" if t in ("f32","f64") else z; dbg = "{:?}"
                o.append(f"const C{i}_{j}:{t}=f{i}({','.join(v)});static T{i}_{j}:{t}=C{i}_{j};"); calls.append(f'{{let r=f{i}({",".join(f"bb({x})" for x in v)});println!("{i}.{j} {dbg} {dbg} {dbg}",{sh(f"C{i}_{j}")},{sh(f"T{i}_{j}")},{sh("r")});}}')
        return "\n".join(o)+"\nfn main(){\n"+"\n".join(calls)+"\n}\n"
if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for x in range(int(sys.argv[2]), int(sys.argv[2])+int(sys.argv[3])): (out/f"k{x}.rs").write_text(G(x).program())
