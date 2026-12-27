// Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
// Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
//! The reader. It takes what a compiler prints, one line at a time, and says what each line means.
//! The same code runs inside the page (as WebAssembly) and in the program that starts the compiler.

/// Puts `s` into `o` as a JSON string.
pub fn quote(o: &mut String, s: &str) {
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            c if (c as u32) < 32 || c == '\u{2028}' || c == '\u{2029}' => {
                o.push_str(&format!("\\u{:04x}", c as u32))
            }
            c => o.push(c),
        }
    }
    o.push('"');
}

/// Takes out colour codes and other control characters.
pub fn plain(s: &str) -> String {
    let mut o = String::with_capacity(s.len());
    let mut it = s.chars().peekable();
    while let Some(c) = it.next() {
        if c == '\u{1b}' {
            match it.peek() {
                Some('[') => {
                    it.next();
                    for d in it.by_ref() {
                        if ('@'..='~').contains(&d) { break; }
                    }
                }
                Some(']') => {
                    for d in it.by_ref() {
                        if d == '\u{7}' || d == '\\' { break; }
                    }
                }
                _ => { it.next(); }
            }
        } else if c == '\t' {
            o.push_str("    ");
        } else if !c.is_control() {
            o.push(c);
        }
    }
    o
}

#[derive(Default)]
struct Finding { bad: bool, code: String, says: String, file: String, line: u32, col: u32, text: Vec<String>, at: f64 }

#[derive(Default)]
pub struct Reader { stage: i32, open: Option<Finding> }

struct Ev { o: String }
impl Ev {
    fn new(k: &str, t: f64) -> Ev { Ev { o: format!("{{\"k\":\"{k}\",\"t\":{}", t as i64) } }
    fn s(mut self, k: &str, v: &str) -> Ev { self.o.push_str(&format!(",\"{k}\":")); quote(&mut self.o, v); self }
    fn n(mut self, k: &str, v: i64) -> Ev { self.o.push_str(&format!(",\"{k}\":{v}")); self }
    fn put(mut self, out: &mut String) { self.o.push('}'); if !out.is_empty() { out.push(','); } out.push_str(&self.o); }
}

fn number(s: &str) -> Option<i64> {
    let d: String = s.trim().chars().take_while(|c| c.is_ascii_digit()).collect();
    d.parse().ok()
}
fn word(s: &str) -> bool { !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || "_-:.".contains(c)) }

/// `error[E0382]: words` gives (true, "E0382", "words").
fn heading(l: &str) -> Option<(bool, String, String)> {
    for (w, bad) in [("error", true), ("warning", false)] {
        let Some(r) = l.strip_prefix(w) else { continue };
        if let Some(r) = r.strip_prefix(": ") { return Some((bad, String::new(), r.to_string())); }
        if let Some(r) = r.strip_prefix('[') {
            if let Some((c, r)) = r.split_once("]: ") { return Some((bad, c.to_string(), r.to_string())); }
        }
    }
    None
}
/// `  --> src/main.rs:4:9` gives the file, the line and the column.
fn place(l: &str) -> Option<(String, u32, u32)> {
    let r = l.trim_start().strip_prefix("--> ")?;
    let mut p = r.rsplitn(3, ':');
    let (c, n) = (p.next()?.trim().parse().ok()?, p.next()?.parse().ok()?);
    Some((p.next()?.to_string(), n, c))
}
/// A line that belongs to the finding above it: `12 | code`, ` | ^^^`, ` = note: ..`, `...`
fn belongs(l: &str) -> bool {
    let t = l.trim_start();
    if t.starts_with('|') || t.starts_with("= ") || t.starts_with("--> ") || t.starts_with("::: ") || t == "..." { return true; }
    let d = t.trim_start_matches(|c: char| c.is_ascii_digit());
    d.len() < t.len() && (d.starts_with(" |") || d.starts_with(" + ") || d.starts_with(" - ") || d.starts_with(" ~ "))
}

impl Reader {
    pub fn new() -> Reader { Reader::default() }

    fn shut(&mut self, out: &mut String) {
        let Some(f) = self.open.take() else { return };
        // A closing summary such as "could not compile `x`" isn't a finding of its own.
        if f.file.is_empty() && f.text.is_empty() {
            let sum = f.says.starts_with("could not compile") || f.says.starts_with("aborting due to") || f.says.contains(" warning emitted") || f.says.contains(" warnings emitted") || (f.says.starts_with('`') && f.says.contains("generated"));
            if sum { return Ev::new(if f.bad { "bad" } else { "line" }, f.at).s("s", &f.says).put(out); }
        }
        Ev::new(if f.bad { "err" } else { "warn" }, f.at).s("code", &f.code).s("s", &f.says).s("file", &f.file)
            .n("line", f.line as i64).n("col", f.col as i64).s("text", &f.text.join("\n")).put(out);
    }

    /// Reads one line that came `t` thousandths of a second after the start. Adds to `out` what it means.
    pub fn line(&mut self, t: f64, raw: &str, out: &mut String) {
        let l = plain(raw);
        let l = l.trim_end();
        if let Some(f) = &mut self.open {
            if belongs(l) {
                if let (true, Some((p, n, c))) = (f.file.is_empty(), place(l)) { f.file = p; f.line = n; f.col = c; }
                else if f.text.len() < 60 { f.text.push(l.to_string()); }
                return;
            }
            self.shut(out);
        }
        if l.is_empty() { return; }
        if let Some((bad, code, says)) = heading(l) {
            self.open = Some(Finding { bad, code, says, at: t, ..Finding::default() });
            return;
        }
        if let Some(r) = l.strip_prefix("== ") {
            if let Some(r) = r.strip_prefix("finished: ") { return Ev::new("done", t).s("s", r).put(out); }
            if let Some(r) = r.strip_prefix("stage ") {
                if let Some(n) = number(r) {
                    self.stage = n as i32;
                    let s = r.trim_start_matches(|c: char| c.is_ascii_digit()).trim_start_matches(':').trim();
                    return Ev::new("stage", t).n("n", n).s("s", s).put(out);
                }
            }
            if r.contains("equal, byte for byte") { return Ev::new("equal", t).s("s", r).put(out); }
            return Ev::new("part", t).s("s", r).put(out);
        }
        if let Some(r) = l.strip_prefix("names: ") { return Ev::new("unit", t).s("p", "names").s("s", r).put(out); }
        for p in ["survey", "syntax", "code"] {
            if let Some(r) = l.strip_prefix(p).and_then(|r| r.strip_prefix(": ")) {
                if let Some(n) = number(r) { return Ev::new("count", t).s("p", p).n("n", n).put(out); }
            }
        }
        if l.starts_with("-- ") && l.contains("memory left") {
            let g = |k: &str| l.split(k).nth(1).and_then(number).unwrap_or(-1);
            return Ev::new("mem", t).n("left", g("memory left ")).n("swap", g("swap used ")).n("disk", g("disk ")).put(out);
        }
        if let Some(r) = l.strip_prefix("note: ") { return Ev::new("note", t).s("s", r).put(out); }
        if l.starts_with("skipped ") || l.starts_with("not compiled: ") { return Ev::new("skip", t).s("s", l).put(out); }
        if self.stage >= 2 && l.starts_with("  ") && !l.starts_with("   ") && word(&l[2..]) {
            return Ev::new("unit", t).s("p", "build").s("s", &l[2..]).put(out);
        }
        let s = l.trim_start();
        for p in ["Compiling ", "Checking ", "Building "] {
            if let Some(r) = s.strip_prefix(p) {
                let mut w = r.split(' ');
                let (n, v) = (w.next().unwrap_or(""), w.next().unwrap_or(""));
                if word(n) { return Ev::new("unit", t).s("p", "build").s("s", n).s("v", v).put(out); }
            }
        }
        // Bazel: `[4 / 30] Running the object step of //library/core:core; 1s ..`
        if let Some((a, r)) = s.strip_prefix('[').and_then(|r| r.split_once(" / ")) {
            if let (Some(a), Some((b, r))) = (number(&a.replace(',', "")), r.split_once(']')) {
                if let Some(b) = number(&b.replace(',', "")) { return Ev::new("prog", t).n("a", a).n("b", b).s("s", r.trim()).put(out); }
            }
        }
        if let Some(r) = s.strip_prefix("test ") {
            for (e, k) in [(" ... ok", "pass"), (" ... FAILED", "fail"), (" ... ignored", "left")] {
                if let Some(n) = r.strip_suffix(e) { return Ev::new(k, t).s("s", n).put(out); }
            }
        }
        if let Some(r) = s.strip_prefix("ok: ") { return Ev::new("pass", t).s("s", r).put(out); }
        if let Some(r) = s.strip_prefix("WRONG: ") { return Ev::new("fail", t).s("s", r).put(out); }
        let good = s.starts_with("Finished ") || s.starts_with("test result: ok") || s.starts_with("INFO: Build completed successfully");
        let bad = s.starts_with("test result: FAILED") || s.starts_with("ERROR: ") || (s.starts_with("found ") && (s.ends_with(" error") || s.ends_with(" errors"))) || s.starts_with("thread '") && s.contains("panicked at");
        Ev::new(if good { "good" } else if bad { "bad" } else { "line" }, t).s("s", l).put(out);
    }

    /// The compiler has stopped: hand over a finding that is still open.
    pub fn end(&mut self, out: &mut String) { self.shut(out); }
}

pub mod small;

// ---- The Signal ID: the SHA-256 of the bytes. Change one byte and it is a different ID. ----

pub fn sha256(data: &[u8]) -> [u8; 32] {
    // The constants are the first 32 bits of the fractions of the square and cube roots of the primes.
    let mut primes = [0u64; 64];
    let (mut n, mut c) = (0, 2u64);
    while n < 64 { if primes[..n].iter().all(|p| c % p != 0) { primes[n] = c; n += 1; } c += 1; }
    let root = |p: u64, cube: bool| -> u32 {
        let (mut lo, mut hi) = (0u128, 1u128 << 37);
        while hi - lo > 1 { let m = (lo + hi) / 2; if cube { if cubed(m) <= big(p, 96) { lo = m } else { hi = m } } else if m * m <= big(p, 64) { lo = m } else { hi = m } }
        lo as u32
    };
    let mut h: [u32; 8] = std::array::from_fn(|i| root(primes[i], false));
    let k: [u32; 64] = std::array::from_fn(|i| root(primes[i], true));
    let mut m = data.to_vec();
    m.push(0x80);
    while m.len() % 64 != 56 { m.push(0); }
    m.extend_from_slice(&((data.len() as u64) * 8).to_be_bytes());
    for b in m.chunks_exact(64) {
        let mut w = [0u32; 64];
        for i in 0..16 { w[i] = u32::from_be_bytes([b[i * 4], b[i * 4 + 1], b[i * 4 + 2], b[i * 4 + 3]]); }
        for i in 16..64 {
            let (x, y) = (w[i - 15], w[i - 2]);
            let s0 = x.rotate_right(7) ^ x.rotate_right(18) ^ (x >> 3);
            let s1 = y.rotate_right(17) ^ y.rotate_right(19) ^ (y >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let mut v = h;
        for i in 0..64 {
            let s1 = v[4].rotate_right(6) ^ v[4].rotate_right(11) ^ v[4].rotate_right(25);
            let t1 = v[7].wrapping_add(s1).wrapping_add((v[4] & v[5]) ^ (!v[4] & v[6])).wrapping_add(k[i]).wrapping_add(w[i]);
            let s0 = v[0].rotate_right(2) ^ v[0].rotate_right(13) ^ v[0].rotate_right(22);
            let t2 = s0.wrapping_add((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
            v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
        }
        for i in 0..8 { h[i] = h[i].wrapping_add(v[i]); }
    }
    let mut o = [0; 32];
    for (i, x) in h.iter().enumerate() { o[i * 4..i * 4 + 4].copy_from_slice(&x.to_be_bytes()); }
    o
}
fn big(p: u64, s: u32) -> u128 { (p as u128) << s }
fn cubed(m: u128) -> u128 { m * m * m }

pub fn signal_id(data: &[u8]) -> String {
    let mut o = String::from("QB-");
    for b in sha256(data) { o.push_str(&format!("{b:02x}")); }
    o
}

#[cfg(test)]
mod tests {
    use super::*;
    fn read(s: &str) -> String { let mut r = Reader::new(); let mut o = String::new(); for (i, l) in s.lines().enumerate() { r.line(i as f64, l, &mut o); } r.end(&mut o); o }
    #[test] fn stages_and_names() {
        let o = read("== stage 1: the first compiler, built by antt\nnames: core\nsurvey: 9844 items\n== finished: stage1\n== stage 2: x\n  mir_optimizer\n-- 12:56:21 memory left 10 GB, swap used 0 GB disk 97G");
        assert_eq!(o, "{\"k\":\"stage\",\"t\":0,\"n\":1,\"s\":\"the first compiler, built by antt\"},{\"k\":\"unit\",\"t\":1,\"p\":\"names\",\"s\":\"core\"},{\"k\":\"count\",\"t\":2,\"p\":\"survey\",\"n\":9844},{\"k\":\"done\",\"t\":3,\"s\":\"stage1\"},{\"k\":\"stage\",\"t\":4,\"n\":2,\"s\":\"x\"},{\"k\":\"unit\",\"t\":5,\"p\":\"build\",\"s\":\"mir_optimizer\"},{\"k\":\"mem\",\"t\":6,\"left\":10,\"swap\":0,\"disk\":97}");
    }
    #[test] fn a_rattle_error() {
        let o = read("error: this place can't be borrowed as mutable\n  --> /w/p.rs:51:27\n   |\n51 | let d=replace(&mut d49);\n   |               ^^^^^^^^\n\nfound 1 error");
        assert!(o.starts_with("{\"k\":\"err\",\"t\":0,\"code\":\"\",\"s\":\"this place can't be borrowed as mutable\",\"file\":\"/w/p.rs\",\"line\":51,\"col\":27,"), "{o}");
        assert!(o.ends_with("{\"k\":\"bad\",\"t\":6,\"s\":\"found 1 error\"}"), "{o}");
    }
    #[test] fn a_rust_error_in_colour() {
        let o = read("\u{1b}[0m\u{1b}[1m\u{1b}[38;5;9merror[E0382]\u{1b}[0m\u{1b}[1m: borrow of moved value: `a`\u{1b}[0m\n --> src/main.rs:4:20\n  |\n4 | b(a);\n  |   ^ here\n  = note: x\n\nerror: could not compile `x` (bin \"x\") due to 1 previous error");
        assert!(o.contains("\"code\":\"E0382\"") && o.contains("\"line\":4,\"col\":20") && o.contains("= note: x") && o.contains("\"k\":\"bad\""), "{o}");
    }
    #[test] fn odd_lines_never_stop_it() {
        for s in ["", "== ", "== stage", "names: ", "[", "[a / b] c", "error", "error[", "--> :", "\u{1b}", "\u{1b}[", "test ", "  é", "-- memory left", "error: x\n --> a:b", "é | é"] { read(s); }
    }
    #[test] fn signal_ids() {
        assert_eq!(signal_id(b"abc"), "QB-ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(signal_id(b""), "QB-e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(signal_id(&[b'a'; 1_000_000]), "QB-cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
        assert_eq!(signal_id(b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"), "QB-248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    }
}
