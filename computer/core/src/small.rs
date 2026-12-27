// Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
// Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
//! Spore size: many files in one small one. It is a plain `.tar.bz2`, so `tar xjf` opens it anywhere.
//! The same files always give the same bytes: no dates, no owner, one order.

pub struct File { pub name: String, pub run: bool, pub data: Vec<u8> }

pub fn pack(mut files: Vec<File>) -> Vec<u8> {
    // Files of one kind sit together, because they look alike.
    files.sort_by(|a, b| (kind(&a.name), &a.name).cmp(&(kind(&b.name), &b.name)));
    let mut t = vec![];
    for f in &files {
        if f.name.len() > 100 {
            // A long name goes in a record of its own, which says how long it is, itself included.
            let mut n = f.name.len() + 7;
            while n.to_string().len() + 7 + f.name.len() != n { n = n.to_string().len() + 7 + f.name.len(); }
            entry(&mut t, "long name", false, b'x', format!("{n} path={}\n", f.name).as_bytes());
        }
        let mut c = f.name.len().min(100);
        while !f.name.is_char_boundary(c) { c -= 1; }
        entry(&mut t, &f.name[..c], f.run, b'0', &f.data);
    }
    t.resize(t.len() + 1024, 0);
    shrink(&t)
}
fn kind(n: &str) -> &str { n.rsplit('/').next().and_then(|n| n.rsplit_once('.')).map_or("", |x| x.1) }
fn entry(t: &mut Vec<u8>, name: &str, run: bool, what: u8, data: &[u8]) {
    let mut h = [0u8; 512];
    h[..name.len()].copy_from_slice(name.as_bytes());
    h[100..108].copy_from_slice(if run { b"0000755\0" } else { b"0000644\0" });
    h[108..116].copy_from_slice(b"0000000\0");
    h[116..124].copy_from_slice(b"0000000\0");
    h[124..136].copy_from_slice(format!("{:011o}\0", data.len()).as_bytes());
    h[136..148].copy_from_slice(b"00000000000\0");
    h[148..156].fill(b' ');
    h[156] = what;
    h[257..265].copy_from_slice(b"ustar\x0000");
    let sum: u32 = h.iter().map(|b| *b as u32).sum();
    h[148..156].copy_from_slice(format!("{sum:06o}\0 ").as_bytes());
    t.extend_from_slice(&h);
    t.extend_from_slice(data);
    t.resize(t.len().next_multiple_of(512), 0);
}

/// Opens one again. A name that would leave the folder is an error, and so are links.
pub fn unpack(b: &[u8], most: usize) -> Result<Vec<File>, String> {
    let t = open(b, most)?;
    let (mut i, mut o, mut long) = (0, vec![], None);
    while let Some(h) = t.get(i..i + 512) {
        if h.iter().all(|b| *b == 0) { return Ok(o); }
        let sum: u32 = h.iter().enumerate().map(|(i, b)| if (148..156).contains(&i) { 32 } else { *b as u32 }).sum();
        let oct = |r: std::ops::Range<usize>| usize::from_str_radix(std::str::from_utf8(&h[r]).unwrap_or("?").trim_matches(['\0', ' ']), 8).ok();
        if oct(148..156) != Some(sum as usize) { return Err("It's damaged: a header doesn't add up.".into()); }
        let n = oct(124..136).ok_or("It's damaged: a size makes no sense.")?;
        let data = t.get(i + 512..(i + 512).saturating_add(n)).ok_or("It ends too soon.")?;
        i = (i + 512 + n).next_multiple_of(512);
        let text = |r: std::ops::Range<usize>| String::from_utf8_lossy(h[r].split(|b| *b == 0).next().unwrap_or(&[])).into_owned();
        match h[156] {
            b'x' => { let s = String::from_utf8_lossy(data).into_owned(); long = s.split_once(" path=").and_then(|(n, p)| { let k = n.parse::<usize>().ok()?.checked_sub(n.len() + 7)?; p.get(..k).map(String::from) }); }
            b'g' | b'5' => {}
            b'0' | 0 => {
                let pre = text(345..500);
                let name = long.take().unwrap_or_else(|| if pre.is_empty() { text(0..100) } else { format!("{pre}/{}", text(0..100)) });
                let name = name.strip_prefix("./").unwrap_or(&name).to_string();
                if name.is_empty() || name.contains(['\\', '\0', ':']) || name.split('/').any(|p| p.is_empty() || p == "." || p == "..") { return Err(format!("{name:?} isn't a safe name, so nothing was opened.")); }
                o.push(File { name, run: oct(100..108).unwrap_or(0) & 0o100 != 0, data: data.to_vec() });
            }
            _ => return Err("There is a link or something else in it that isn't a plain file, so nothing was opened.".into()),
        }
    }
    Err("It ends too soon.".into())
}

// ---- bzip2, both ways ----

const BLOCK: usize = 900_000 - 20;
fn crc(c: u32, b: u8) -> u32 { let mut x = c ^ (b as u32) << 24; for _ in 0..8 { x = if x >> 31 == 1 { x << 1 ^ 0x04c1_1db7 } else { x << 1 }; } x }
fn table() -> [u32; 256] { std::array::from_fn(|i| crc(0, i as u8)) }

struct Bits { o: Vec<u8>, a: u64, n: u32 }
impl Bits { fn put(&mut self, v: u32, n: u32) { self.a = self.a << n | v as u64; self.n += n; while self.n >= 8 { self.n -= 8; self.o.push((self.a >> self.n) as u8); } } }

pub fn shrink(d: &[u8]) -> Vec<u8> {
    let (mut w, t, mut all, mut i) = (Bits { o: b"BZh9".to_vec(), a: 0, n: 0 }, table(), 0u32, 0);
    while i < d.len() {
        let (mut b, mut c) = (Vec::with_capacity(BLOCK + 8), !0u32);
        while i < d.len() && b.len() < BLOCK {
            let run = d[i..].iter().take(255).take_while(|x| **x == d[i]).count();
            for _ in 0..run { c = c << 8 ^ t[((c >> 24) as u8 ^ d[i]) as usize]; }
            b.extend(std::iter::repeat_n(d[i], run.min(4)));
            if run >= 4 { b.push((run - 4) as u8); }
            i += run;
        }
        let c = !c;
        all = all.rotate_left(1) ^ c;
        block(&mut w, &b, c);
    }
    w.put(0x177245, 24); w.put(0x385090, 24); w.put(all >> 16, 16); w.put(all & 0xffff, 16);
    if w.n > 0 { w.put(0, 8 - w.n); }
    w.o
}
/// Sorts every turn of the block. Each round compares twice as many letters as the one before.
fn turns(b: &[u8]) -> Vec<u32> {
    let n = b.len();
    let mut count = vec![0u32; 65537.max(n + 1)];
    let pair = |i: usize| (b[i] as usize) << 8 | b[if i + 1 == n { 0 } else { i + 1 }] as usize;
    for i in 0..n { count[pair(i) + 1] += 1; }
    for i in 0..65536 { count[i + 1] += count[i]; }
    let (mut order, mut rank) = (vec![0u32; n], vec![0u32; n]);
    for (i, r) in rank.iter_mut().enumerate() { *r = count[pair(i)]; }
    let mut at = count.clone();
    for i in 0..n { let p = &mut at[pair(i)]; order[*p as usize] = i as u32; *p += 1; }
    let (mut next, mut k) = (vec![0u32; n], 2);
    let mut new = vec![0u32; n];
    while k < n {
        // `order` is by the first k letters. Step back by k, and it is by the second k. Then sort by the first, and keep ties in place.
        for (j, o) in order.iter().enumerate() { let o = *o as usize; next[j] = (if o >= k { o - k } else { o + n - k }) as u32; }
        at[..n].fill(u32::MAX);
        for i in &next { let r = rank[*i as usize] as usize; if at[r] == u32::MAX { at[r] = r as u32; } order[at[r] as usize] = *i; at[r] += 1; }
        let key = |i: u32| { let j = i as usize + k; (rank[i as usize], rank[if j >= n { j - n } else { j }]) };
        let (mut last, mut r, mut same) = (key(order[0]), 0u32, false);
        for (j, i) in order.iter().enumerate() { let q = key(*i); if q != last { r = j as u32; last = q; } else if j > 0 { same = true; } new[*i as usize] = r; }
        std::mem::swap(&mut rank, &mut new);
        if !same { break; }
        k *= 2;
    }
    order
}
fn block(w: &mut Bits, b: &[u8], c: u32) {
    let (n, order) = (b.len(), turns(b));
    let first = order.iter().position(|i| *i == 0).unwrap_or(0);
    w.put(0x314159, 24); w.put(0x265359, 24); w.put(c >> 16, 16); w.put(c & 0xffff, 16); w.put(0, 1); w.put(first as u32, 24);
    let mut used = [false; 256];
    for x in b { used[*x as usize] = true; }
    w.put((0..16).fold(0, |m, i| m << 1 | used[i * 16..i * 16 + 16].contains(&true) as u32), 16);
    for r in used.chunks(16).filter(|r| r.contains(&true)) { w.put(r.iter().fold(0, |m, u| m << 1 | *u as u32), 16); }
    // Letters seen lately get small numbers, and runs of the newest one are counted.
    let mut front: Vec<u8> = (0..=255u8).filter(|i| used[*i as usize]).collect();
    let end = front.len() as u16 + 1;
    let (mut s, mut zeros) = (Vec::with_capacity(n + 1), 0usize);
    let flush = |s: &mut Vec<u16>, z: &mut usize| { while *z > 0 { s.push(if *z & 1 == 1 { 0 } else { 1 }); *z = (*z - 1) / 2; } };
    for i in &order {
        let x = b[if *i == 0 { n - 1 } else { *i as usize - 1 }];
        let p = front.iter().position(|y| *y == x).unwrap_or(0);
        if p == 0 { zeros += 1; continue; }
        flush(&mut s, &mut zeros);
        front.copy_within(0..p, 1);
        front[0] = x;
        s.push(p as u16 + 1);
    }
    flush(&mut s, &mut zeros);
    s.push(end);
    // Up to six code tables. Every fifty numbers use the table that fits them best, and the tables learn from that.
    let (size, m) = (end as usize + 1, match s.len() { 0..200 => 2, 200..600 => 3, 600..1200 => 4, 1200..2400 => 5, _ => 6 });
    let mut total = vec![0usize; size];
    for x in &s { total[*x as usize] += 1; }
    let (mut len, mut lo, mut left) = (vec![vec![15u32; size]; m], 0, s.len());
    for (k, l) in len.iter_mut().enumerate() {
        let (want, mut got, mut hi) = (left / (m - k), 0, lo);
        while hi < size && (got < want || hi == lo) { got += total[hi]; hi += 1; }
        l[lo..hi.min(size)].fill(0);
        lo = hi.min(size); left -= got.min(left);
    }
    let mut pick = vec![0usize; s.len().div_ceil(50)];
    for _ in 0..8 {
        let mut f = vec![vec![0usize; size]; m];
        for (g, p) in s.chunks(50).zip(pick.iter_mut()) {
            *p = (0..m).min_by_key(|k| g.iter().map(|x| len[*k][*x as usize]).sum::<u32>()).unwrap_or(0);
            for x in g { f[*p][*x as usize] += 1; }
        }
        for (l, f) in len.iter_mut().zip(&f) { *l = lengths(f); }
    }
    w.put(m as u32, 3); w.put(pick.len() as u32, 15);
    let mut front: Vec<usize> = (0..m).collect();
    for p in &pick { let j = front.iter().position(|x| x == p).unwrap_or(0); for _ in 0..j { w.put(1, 1); } w.put(0, 1); front[..=j].rotate_right(1); }
    let mut codes = vec![];
    for l in &len {
        let mut now = l[0];
        w.put(now, 5);
        for x in l { while now < *x { w.put(2, 2); now += 1; } while now > *x { w.put(3, 2); now -= 1; } w.put(0, 1); }
        let (mut c, mut v) = (0, vec![0u32; size]);
        for n in 1..=17 { for i in 0..size { if l[i] == n { v[i] = c; c += 1; } } c <<= 1; }
        codes.push(v);
    }
    for (g, p) in s.chunks(50).zip(&pick) { for x in g { w.put(codes[*p][*x as usize], len[*p][*x as usize]); } }
}
/// How long each code should be: never more than 17 bits, so counts are flattened until that holds.
fn lengths(f: &[usize]) -> Vec<u32> {
    let mut f: Vec<usize> = f.iter().map(|x| (*x).max(1) << 8).collect();
    loop {
        let n = f.len();
        let mut heap: std::collections::BinaryHeap<_> = f.iter().enumerate().map(|(i, x)| std::cmp::Reverse((*x, i))).collect();
        let (mut up, mut id) = (vec![0usize; 2 * n], n);
        while heap.len() > 1 { let (std::cmp::Reverse(a), std::cmp::Reverse(b)) = (heap.pop().unwrap(), heap.pop().unwrap()); up[a.1] = id; up[b.1] = id; heap.push(std::cmp::Reverse((a.0 + b.0, id))); id += 1; }
        let mut d = vec![0u32; id];
        for i in (0..id - 1).rev() { d[i] = d[up[i]] + 1; }
        if d[..n].iter().all(|x| *x <= 17) { d.truncate(n); return d; }
        for x in &mut f { *x = (*x / 2 >> 8).max(1) << 8; }
    }
}

struct Take<'a> { b: &'a [u8], i: usize, a: u64, n: u32 }
impl Take<'_> {
    fn get(&mut self, n: u32) -> Result<u32, String> {
        while self.n < n { self.a = self.a << 8 | *self.b.get(self.i).ok_or("It ends too soon.")? as u64; self.i += 1; self.n += 8; }
        self.n -= n;
        Ok((self.a >> self.n & ((1 << n) - 1)) as u32)
    }
}
/// Opens bzip2 and gives at most `most` bytes, so that a small file can't fill the memory.
pub fn open(b: &[u8], most: usize) -> Result<Vec<u8>, String> {
    let bad = || "It's damaged, or it isn't a .tar.bz2 file.".to_string();
    let level = match b { [b'B', b'Z', b'h', l @ b'1'..=b'9', ..] => (l - b'0') as usize * 100_000, _ => return Err(bad()) };
    let (mut r, mut o, mut all, t) = (Take { b, i: 4, a: 0, n: 0 }, vec![], 0u32, table());
    loop {
        let mark = (r.get(24)?, r.get(24)?);
        let want = r.get(16)? << 16 | r.get(16)?;
        if mark == (0x177245, 0x385090) { return if want == all { Ok(o) } else { Err(bad()) }; }
        if mark != (0x314159, 0x265359) || r.get(1)? != 0 { return Err(bad()); }
        let first = r.get(24)? as usize;
        let rows = r.get(16)?;
        let mut front = vec![];
        for i in 0..16 { if rows >> (15 - i) & 1 == 1 { let m = r.get(16)?; for j in 0..16 { if m >> (15 - j) & 1 == 1 { front.push((i * 16 + j) as u8); } } } }
        let (m, groups) = (r.get(3)? as usize, r.get(15)? as usize);
        if front.is_empty() || !(2..=6).contains(&m) || groups == 0 { return Err(bad()); }
        let (end, mut order, mut pick) = (front.len() + 1, (0..m).collect::<Vec<_>>(), vec![]);
        for _ in 0..groups { let mut j = 0; while r.get(1)? == 1 { j += 1; if j >= m { return Err(bad()); } } order[..=j].rotate_right(1); pick.push(order[0]); }
        let mut tables = vec![];
        for _ in 0..m {
            let (mut l, mut v) = (r.get(5)?, vec![]);
            for _ in 0..=end { loop { if !(1..=20).contains(&l) { return Err(bad()); } if r.get(1)? == 0 { break; } l = if r.get(1)? == 0 { l + 1 } else { l - 1 }; } v.push(l); }
            // For each length: the first code, how many there are, and where they start.
            let (mut t, mut sym, mut c) = ([(0u32, 0u32, 0usize); 21], vec![], 0u32);
            for n in 1..=20 { let k = sym.len(); sym.extend((0..v.len()).filter(|i| v[*i] == n as u32)); let q = (sym.len() - k) as u32; t[n] = (c, q, k); c = (c + q) << 1; }
            tables.push((t, sym));
        }
        let (mut last, mut run, mut step, mut done) = (Vec::<u8>::new(), 0usize, 1usize, false);
        'g: for p in &pick {
            for _ in 0..50 {
                let (mut c, mut n) = (0, 0);
                let x = loop { c = c << 1 | r.get(1)?; n += 1; if n > 20 { return Err(bad()); } let (f, q, k) = tables[*p].0[n]; if c >= f && c - f < q { break tables[*p].1[k + (c - f) as usize]; } };
                if x < 2 { run += step << x; step <<= 1; if run > level { return Err(bad()); } continue; }
                if run > 0 { last.extend(std::iter::repeat_n(front[0], run)); run = 0; step = 1; }
                if x == end { done = true; break 'g; }
                front[..x].rotate_right(1);
                last.push(front[0]);
                if last.len() > level { return Err(bad()); }
            }
        }
        if !done || first >= last.len() || last.len() > level { return Err(bad()); }
        let mut at = [0usize; 257];
        for x in &last { at[*x as usize + 1] += 1; }
        for i in 0..256 { at[i + 1] += at[i]; }
        let mut next = vec![0u32; last.len()];
        for (i, x) in last.iter().enumerate() { next[at[*x as usize]] = i as u32; at[*x as usize] += 1; }
        let (mut p, mut c, mut same, mut was) = (next[first] as usize, !0u32, 0, None);
        for _ in 0..last.len() {
            let x = last[p]; p = next[p] as usize;
            let k = if same == 4 { same = 0; let k = (was.unwrap_or(0), x as usize); was = None; k } else { same = if was == Some(x) { same + 1 } else { 1 }; was = Some(x); (x, 1) };
            if o.len() + k.1 > most { return Err("There is more in it than this will open.".into()); }
            for _ in 0..k.1 { c = c << 8 ^ t[((c >> 24) as u8 ^ k.0) as usize]; }
            o.extend(std::iter::repeat_n(k.0, k.1));
        }
        if !c != want { return Err(bad()); }
        all = all.rotate_left(1) ^ want;
    }
}

#[cfg(test)] mod tests {
    use super::*;
    fn noise(n: usize, mut s: u64, of: u64) -> Vec<u8> { (0..n).map(|_| { s ^= s << 13; s ^= s >> 7; s ^= s << 17; (s % of) as u8 }).collect() }
    #[test] fn everything_comes_back() {
        for n in [0, 1, 2, 3, 4, 5, 49, 50, 51, 255, 256, 259, 260, 1000, 40_000] { for of in [1, 2, 7, 256] { let d = noise(n, 7 + n as u64, of); assert_eq!(open(&shrink(&d), 1 << 30).unwrap(), d, "{n} {of}"); } }
        let mut d = b"abab".repeat(9000); d.extend(noise(30_000, 3, 5)); d.extend([0; 5000]);
        assert_eq!(open(&shrink(&d), 1 << 30).unwrap(), d);
    }
    #[test] fn more_than_one_block() { let d = noise(2_000_000, 9, 60); assert_eq!(open(&shrink(&d), 1 << 30).unwrap(), d); }
    #[test] fn files_come_back_and_the_order_is_no_matter() {
        let f = |n: &str, r| File { name: n.into(), run: r, data: n.repeat(40).into() };
        let long = format!("{}/é/{}.rs", "a".repeat(98), "b".repeat(150));
        let a = pack(vec![f("src/main.rs", false), f("go.sh", true), f(&long, false), File { name: "empty".into(), run: false, data: vec![] }]);
        assert_eq!(a, pack(vec![File { name: "empty".into(), run: false, data: vec![] }, f(&long, false), f("go.sh", true), f("src/main.rs", false)]));
        let o = unpack(&a, 1 << 20).unwrap();
        assert_eq!(o.len(), 4);
        assert!(o.iter().all(|x| x.name == "empty" || x.data == x.name.repeat(40).as_bytes()) && o.iter().any(|x| x.name == long) && o.iter().all(|x| x.run == (x.name == "go.sh")));
    }
    #[test] fn a_bad_file_is_an_error_and_never_a_crash() {
        let a = pack(vec![File { name: "x.rs".into(), run: false, data: noise(3000, 1, 30) }]);
        for i in 0..a.len() { assert!(unpack(&a[..i], 1 << 20).is_err()); }
        for i in 0..a.len() * 8 { let mut b = a.clone(); b[i / 8] ^= 1 << (i % 8); if let Ok(o) = unpack(&b, 1 << 20) { assert_eq!(o[0].data, noise(3000, 1, 30)); } }
        assert!(unpack(&a, 1000).is_err());
        for n in ["../x", "/x", "a/../../x", "a//b", "c:\\x"] { assert!(unpack(&pack(vec![File { name: n.into(), run: false, data: vec![1] }]), 1 << 20).is_err()); }
    }
}
