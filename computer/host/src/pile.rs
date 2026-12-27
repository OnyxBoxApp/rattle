// Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
// Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
//! Recycling. Every project builds its pieces in one shared pile, so the next project uses them again.
//! After each build, pieces that nobody has used for two weeks go, and then the oldest until the pile is under its limit.
//! Finished programs stay in the project's own `target` folder, where they always were.
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

const MARK: &str = ".onyx-rattle-pile";
const OLD: u64 = 14 * 24 * 3600;
fn now() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0) }
fn changed(p: &Path) -> u64 { fs::symlink_metadata(p).and_then(|m| m.modified()).ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs()).unwrap_or(0) }
fn inside(p: &Path) -> Vec<PathBuf> { fs::read_dir(p).into_iter().flatten().flatten().map(|e| e.path()).collect() }
fn real_dir(p: &Path) -> bool { fs::symlink_metadata(p).is_ok_and(|m| m.is_dir()) }
pub fn size(p: &Path) -> u64 { match fs::symlink_metadata(p) { Ok(m) if m.is_dir() => inside(p).iter().map(|p| size(p)).sum(), Ok(m) => m.len(), Err(_) => 0 } }
fn drop_it(p: &Path) { let _ = if real_dir(p) { fs::remove_dir_all(p) } else { fs::remove_file(p) }; }
fn name(p: &Path) -> String { p.file_name().unwrap_or_default().to_string_lossy().into_owned() }

/// Every mark of a piece in a text: sixteen of 0-9a-f after a dash or a slash.
pub fn marks(s: &str) -> Vec<String> {
    let (b, mut o) = (s.as_bytes(), vec![]);
    for i in 1..b.len().saturating_sub(15) {
        if matches!(b[i - 1], b'-' | b'/' | b'\\') && b[i..i + 16].iter().all(|c| matches!(c, b'0'..=b'9' | b'a'..=b'f')) && !b.get(i + 16).is_some_and(|c| c.is_ascii_alphanumeric()) { o.push(s[i..i + 16].to_string()); }
    }
    o
}
/// Makes the pile. A folder that is already there without our mark is somebody else's, and it is never swept.
pub fn ready(pile: &Path) -> Result<(), String> {
    if !pile.exists() { fs::create_dir_all(pile).and_then(|_| fs::write(pile.join(MARK), "This pile is made and swept by onyx-rattle. You can delete all of it at any time.\n")).map_err(|e| e.to_string())?; }
    if pile.join(MARK).is_file() { Ok(()) } else { Err(format!("{} is not a pile of ours.", pile.display())) }
}
/// The folders that hold pieces: `debug`, `release`, and the same under the name of another machine.
fn floors(pile: &Path) -> Vec<PathBuf> {
    let is = |p: &PathBuf| real_dir(p) && ["deps", ".fingerprint", "build", "incremental"].iter().any(|n| real_dir(&p.join(n)));
    let first: Vec<_> = inside(pile).into_iter().filter(|p| real_dir(p)).collect();
    first.iter().filter(|p| is(p)).cloned().chain(first.iter().filter(|p| !is(p)).flat_map(|p| inside(p)).filter(is)).collect()
}
#[derive(Default)]
pub struct Swept { pub gone: u64, pub size: u64 }
/// Sweeps the pile. `used` is what this build used. Nothing is touched while a compiler is working in it.
pub fn sweep(pile: &Path, used: &[String], most: u64) -> Swept {
    if ready(pile).is_err() { return Swept::default(); }
    let book = pile.join("used.txt");
    let mut last: HashMap<String, u64> = fs::read_to_string(&book).unwrap_or_default().lines().filter_map(|l| l.split_once(' ').and_then(|(m, t)| Some((m.to_string(), t.parse().ok()?)))).collect();
    let t = now();
    for m in used { last.insert(m.clone(), t); }
    let (mut all, mut gone) = (0, 0);
    let mut pieces: HashMap<(PathBuf, String), (u64, u64, Vec<PathBuf>)> = HashMap::new();
    for f in floors(pile) {
        let Ok(lock) = fs::OpenOptions::new().create(true).truncate(false).write(true).open(f.join(".cargo-build-lock")) else { continue };
        if lock.try_lock().is_err() { all += size(&f); continue; }
        let mut put = |p: PathBuf| {
            let n = name(&p);
            let m = marks(&format!("-{}", n.replace('.', "/"))).into_iter().next();
            let (s, c) = (size(&p), changed(&p));
            all += s;
            let e = pieces.entry((f.clone(), m.clone().unwrap_or(n))).or_default();
            e.0 = e.0.max(c).max(m.and_then(|m| last.get(&m).copied()).unwrap_or(0)); e.1 += s; e.2.push(p);
        };
        for d in ["deps", ".fingerprint", "incremental"] { inside(&f.join(d)).into_iter().for_each(&mut put); }
        for p in inside(&f.join("build")) { if marks(&name(&p)).is_empty() && real_dir(&p) { inside(&p).into_iter().for_each(&mut put); } else { put(p); } }
    }
    let mut v: Vec<_> = pieces.into_iter().map(|((_, m), (a, s, p))| (a, s, p, m)).collect();
    v.sort_by_key(|x| x.0);
    let full = all > most;
    for (a, s, p, m) in v {
        // What was used in the last ten minutes stays, whatever the limit is: that is this build.
        if a + 600 > t || !(a + OLD < t || full && all > most / 5 * 4) { continue; }
        p.iter().for_each(|p| drop_it(p));
        last.remove(&m);
        all -= s; gone += s;
    }
    let _ = fs::write(&book, last.iter().filter(|(_, a)| **a + OLD > t).map(|(m, a)| format!("{m} {a}\n")).collect::<String>());
    Swept { gone, size: all }
}

/// The scraps in a project's own `target` folder: what builds leave, and never the finished programs.
pub fn scraps(project: &Path) -> Vec<PathBuf> {
    let t = project.join("target");
    if !project.join("Cargo.toml").is_file() || !real_dir(&t) || !fs::read_to_string(t.join("CACHEDIR.TAG")).is_ok_and(|s| s.starts_with("Signature: 8a477f597d28d172789f06886806bc55")) { return vec![]; }
    floors(&t).iter().flat_map(|f| ["deps", ".fingerprint", "build", "incremental"].map(|n| f.join(n))).filter(|p| real_dir(p)).collect()
}
pub fn clear(project: &Path) -> u64 { let v = scraps(project); let n = v.iter().map(|p| size(p)).sum(); v.iter().for_each(|p| drop_it(p)); n }
/// Every project under a folder that has scraps.
pub fn find(at: &Path, o: &mut Vec<(PathBuf, u64)>) {
    let s: u64 = scraps(at).iter().map(|p| size(p)).sum();
    if s > 0 { o.push((at.to_path_buf(), s)); }
    for p in inside(at) { let n = name(&p); if real_dir(&p) && n != "target" && n != "node_modules" && !n.starts_with('.') { find(&p, o); } }
}

#[cfg(test)] mod tests {
    use super::*;
    fn at(n: &str) -> PathBuf { let p = std::env::temp_dir().join(format!("onyx-pile-{}-{n}", std::process::id())); let _ = fs::remove_dir_all(&p); p }
    fn piece(p: &Path, m: &str, n: usize, ago: u64) {
        for (d, f) in [("deps", format!("libx-{m}.rlib")), ("deps", format!("x-{m}.x.0a1b2c3d4e5f6a7b-cgu.0.rcgu.o")), (".fingerprint", format!("x-{m}"))] {
            fs::create_dir_all(p.join("debug").join(d)).unwrap();
            let f = p.join("debug").join(d).join(f); fs::write(&f, vec![0; n]).unwrap();
            fs::File::options().write(true).open(&f).unwrap().set_modified(SystemTime::now() - std::time::Duration::from_secs(ago)).unwrap();
        }
    }
    #[test] fn marks_are_found() { assert_eq!(marks("/deps/liba-01a58c990f5403da.rlib a-01A58c990f5403da b-01a58c990f5403da9"), ["01a58c990f5403da"]); }
    #[test] fn old_pieces_go_and_used_ones_stay() {
        let p = at("old"); ready(&p).unwrap(); let (a, b, c) = ("aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb", "cccccccccccccccc");
        piece(&p, a, 1000, OLD + 99); piece(&p, b, 1000, OLD + 99); piece(&p, c, 1000, 3600);
        let s = sweep(&p, &[b.into()], 1 << 30); assert_eq!((s.gone, s.size), (3000, 6000));
        assert!(!p.join(format!("debug/deps/libx-{a}.rlib")).exists() && p.join(format!("debug/deps/libx-{b}.rlib")).exists());
        // Over the limit: the one used longest ago goes, and the one in use stays even so.
        let s = sweep(&p, &[], 1000); assert_eq!((s.gone, s.size), (3000, 3000)); assert!(p.join(format!("debug/deps/libx-{b}.rlib")).exists());
        fs::remove_dir_all(p).unwrap();
    }
    #[test] fn somebody_elses_folder_is_left_alone() { let p = at("not"); piece(&p, "aaaaaaaaaaaaaaaa", 10, OLD * 2); assert!(ready(&p).is_err()); assert_eq!(sweep(&p, &[], 0).gone, 0); assert!(p.join("debug/deps/libx-aaaaaaaaaaaaaaaa.rlib").exists()); fs::remove_dir_all(p).unwrap(); }
    #[test] fn it_waits_while_a_compiler_works() { let p = at("lock"); ready(&p).unwrap(); piece(&p, "aaaaaaaaaaaaaaaa", 10, OLD * 2); let f = fs::File::create(p.join("debug/.cargo-build-lock")).unwrap(); f.lock().unwrap(); assert_eq!(sweep(&p, &[], 0).gone, 0); drop(f); assert_eq!(sweep(&p, &[], 0).gone, 30); fs::remove_dir_all(p).unwrap(); }
    #[test] fn clearing_keeps_the_program() {
        let p = at("clear"); piece(&p.join("target"), "aaaaaaaaaaaaaaaa", 10, 0); fs::write(p.join("target/debug/x"), "program").unwrap(); fs::write(p.join("Cargo.toml"), "").unwrap();
        assert_eq!(clear(&p), 0); fs::write(p.join("target/CACHEDIR.TAG"), "Signature: 8a477f597d28d172789f06886806bc55\n").unwrap();
        assert_eq!(clear(&p), 30); assert!(p.join("target/debug/x").is_file() && !p.join("target/debug/deps").exists()); fs::remove_dir_all(p).unwrap();
    }
}
