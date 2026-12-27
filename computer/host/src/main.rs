// Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
// Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
//! Onyx Rattle. It starts a compiler, shows every line on a page that only this computer can open,
//! keeps small documents, and passes questions to the brain that you plug in.
//!
//! It uses nothing but Rust's own library. It opens one door, on 127.0.0.1, behind a key that is new each time.
mod pile;
use onyx_core::small::{pack, unpack, File};
use onyx_core::{quote, sha256, signal_id, Reader};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{IpAddr, TcpListener, TcpStream, ToSocketAddrs};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

const PAGE: &[u8] = include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/../page/built.html"));
/// The Signal IDs of the code that this was built from. `onyx-rattle signal` prints them.
const SIGNAL: &str = include_str!("../../SIGNAL.txt");
const LEGAL: [&str; 6] = [include_str!("../../NOTICE"), include_str!("../../THIRD_PARTY.md"), include_str!("../../LICENSE"), include_str!("../../page/fonts/geist.txt"), include_str!("../../page/fonts/geistmono.txt"), include_str!("../../page/fonts/leaguegothic.txt")];
const BIGGEST: usize = 4 << 20;

#[derive(Default)]
struct Live { lines: Vec<(u64, String)>, run: u64, busy: bool, pid: u32, stop: bool, name: String, code: Option<i32>, fresh: u32, made: u32, used: Vec<String>, program: Option<(String, u64)>, pile: Option<String> }
struct App { key: String, port: u16, home: PathBuf, folder: Option<PathBuf>, watch: Vec<String>, live: Mutex<Live>, bell: Condvar, most: u64, shares: bool }
type Answer = Result<Vec<u8>, String>;

fn main() {
    let mut a = std::env::args().skip(1).peekable();
    let (mut folder, mut watch, mut port, mut open, mut home, mut most) = (None, vec![], 0u16, true, None, 2_000_000_000u64);
    while let Some(x) = a.next() {
        match x.as_str() {
            "read" => return read_only(),
            "license" => { println!("{}", LEGAL.join("\n\n")); return; }
            "signal" => { print!("{SIGNAL}"); return; }
            "small" => {
                let (Some(f), to) = (a.next(), a.next().unwrap_or(".".into())) else { eprintln!("Which folder?"); std::process::exit(2) };
                match std::fs::canonicalize(&f).map_err(|e| e.to_string()).and_then(|f| small(&f, Path::new(&to))) {
                    Ok(p) => { println!("{}\n{} files, {} -> {}\nOpened again: every byte is the same\n{}", p.at.display(), p.files, mb(p.before), mb(p.after as u64), p.id); if !p.left.is_empty() { println!("Left out: {}", p.left.join(", ")); } }
                    Err(e) => { eprintln!("{f}: {e}"); std::process::exit(1) }
                }
                return;
            }
            "recycle" => {
                let (mut v, l) = (vec![], a.collect::<Vec<_>>());
                for f in l.iter().filter(|x| *x != "--clear") { if let Ok(f) = std::fs::canonicalize(f) { pile::find(&f, &mut v); } }
                v.sort_by_key(|x| std::cmp::Reverse(x.1));
                let go = l.iter().any(|x| x == "--clear");
                for (p, n) in &v { println!("{:>9}  {}", mb(if go { pile::clear(p) } else { *n }), p.display()); }
                println!("{:>9}  {}", mb(v.iter().map(|x| x.1).sum()), if go { "cleared. The finished programs are still there." } else { "of scraps. Add --clear to clear them. Finished programs stay." });
                return;
            }
            "id" => { for f in a { match std::fs::read(&f) { Ok(b) => println!("{}  {f}", signal_id(&b)), Err(e) => eprintln!("{f}: {e}") } } return; }
            "watch" => { watch = a.by_ref().collect(); }
            "--port" => port = a.next().and_then(|p| p.parse().ok()).unwrap_or(0),
            "--pile" => most = a.next().and_then(|p| p.parse::<f64>().ok()).map(|g| (g * 1e9) as u64).unwrap_or(most),
            "--home" => home = a.next().map(PathBuf::from),
            "--no-open" => open = false,
            "-h" | "--help" | "help" => { println!("{HELP}"); return; }
            f if !f.starts_with('-') => folder = Some(PathBuf::from(f)),
            f => { eprintln!("I don't know {f}.\n\n{HELP}"); std::process::exit(2) }
        }
    }
    let home = home.unwrap_or_else(|| PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join("OnyxRattle"));
    let folder = folder.map(|f| if f.is_file() { opened(&f, &home).unwrap_or_else(|e| { eprintln!("{}: {e}", f.display()); std::process::exit(2) }) } else { f });
    let folder = folder.map(|f| std::fs::canonicalize(&f).unwrap_or_else(|e| { eprintln!("{}: {e}", f.display()); std::process::exit(2) }));
    let door = TcpListener::bind(("127.0.0.1", port)).unwrap_or_else(|e| { eprintln!("I couldn't open a door on this computer: {e}"); std::process::exit(1) });
    let port = door.local_addr().map(|a| a.port()).unwrap_or(port);
    let app = Arc::new(App { key: new_key(), port, home, folder, watch, live: Mutex::default(), bell: Condvar::new(), most, shares: shares() });
    let at = format!("http://127.0.0.1:{port}/#{}", app.key);
    println!("Onyx Rattle is open at {at}\nOnly this computer can open it. Press Ctrl-C to close.\nCopyright (C) 2026 Onyx Box. Free software under the AGPL, version 3, with no warranty: onyx-rattle license");
    if !app.watch.is_empty() { let w = app.watch.clone(); start(&app, w.join(" "), w, None, None); }
    if open { let _ = Command::new(if cfg!(target_os = "macos") { "open" } else { "xdg-open" }).arg(&at).stdout(Stdio::null()).stderr(Stdio::null()).spawn(); }
    for s in door.incoming().flatten() {
        let app = app.clone();
        std::thread::spawn(move || { let _ = answer(&app, s); });
    }
}
const HELP: &str = "onyx-rattle [FOLDER]            open the computer, with that project in it
onyx-rattle watch COMMAND ...   open it and watch that command, such as: watch cargo build
onyx-rattle NAME-small.tar.bz2  open a packed project and build straight from it
onyx-rattle small FOLDER [TO]   pack a project's code into one small file
onyx-rattle recycle FOLDER ...  find what old builds left behind; --clear clears it
onyx-rattle read < LOG          say what each line of a compiler's log means, as JSON
onyx-rattle license             the license, and everyone's credits
onyx-rattle signal              the Signal IDs of the code it was built from
onyx-rattle id FILE ...         give the Signal ID of files
  --port N   --home FOLDER   --pile GB (2)   --no-open";

fn read_only() {
    let (mut r, t0, mut o) = (Reader::new(), Instant::now(), String::new());
    for l in BufReader::new(std::io::stdin()).split(b'\n').map_while(Result::ok) { r.line(t0.elapsed().as_millis() as f64, &String::from_utf8_lossy(&l), &mut o); if !o.is_empty() { println!("{o}"); o.clear(); } }
    r.end(&mut o);
    if !o.is_empty() { println!("{o}"); }
}
fn new_key() -> String {
    let mut b = [0u8; 16];
    if std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut b)).is_err() { eprintln!("This computer gave me no random numbers, so I can't make a safe key."); std::process::exit(1) }
    b.iter().map(|x| format!("{x:02x}")).collect()
}
fn same(a: &str, b: &str) -> bool { a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0, |x, (a, b)| x | (a ^ b)) == 0 }

// ---- The door ----

fn answer(app: &Arc<App>, mut s: TcpStream) -> std::io::Result<()> {
    s.set_read_timeout(Some(Duration::from_secs(20)))?;
    let mut r = BufReader::new(s.try_clone()?).take(32 << 10);
    let mut first = String::new();
    r.read_line(&mut first)?;
    let mut w = first.split(' ');
    let (how, path) = (w.next().unwrap_or("").to_string(), w.next().unwrap_or("").to_string());
    let (mut host, mut key, mut from, mut size) = (String::new(), String::new(), String::new(), 0usize);
    loop {
        let mut l = String::new();
        if r.read_line(&mut l)? == 0 || l.trim().is_empty() { break; }
        if let Some((n, v)) = l.split_once(':') {
            let v = v.trim().to_string();
            match n.to_ascii_lowercase().as_str() { "host" => host = v, "x-key" => key = v, "origin" => from = v, "content-length" => size = v.parse().unwrap_or(usize::MAX), _ => {} }
        }
    }
    // A page on another site can reach 127.0.0.1 too. It has the wrong Host or Origin, and it never has the key.
    let ours = [format!("127.0.0.1:{}", app.port), format!("localhost:{}", app.port)];
    if !ours.contains(&host) || (!from.is_empty() && !ours.iter().any(|o| from == format!("http://{o}"))) { return send(&mut s, 403, "text/plain", b"This door is only for this computer."); }
    let (path, ask) = path.split_once('?').map(|(a, b)| (a.to_string(), b.to_string())).unwrap_or((path, String::new()));
    if how == "GET" && path == "/" { return send(&mut s, 200, "text/html; charset=utf-8", PAGE); }
    if !same(&key, &app.key) { return send(&mut s, 403, "text/plain", b"The key is missing. Open the address that Onyx Rattle printed."); }
    if size > BIGGEST { return send(&mut s, 413, "text/plain", b"That is more than 4 MB."); }
    let mut body = vec![0; size];
    r.set_limit(size as u64);
    r.read_exact(&mut body)?;
    let body = String::from_utf8_lossy(&body).into_owned();
    let n = part(&ask, "n");
    let out = match (how.as_str(), path.as_str()) {
        ("GET", "/about") => about(app),
        ("GET", "/live") => return live(app, s),
        ("POST", "/go") => go(app, &part(&ask, "do"), &body),
        ("POST", "/stop") => { stop(app); Ok(b"{}".to_vec()) }
        ("GET", "/code") => code(app, &n),
        ("POST", "/small") => small_page(app),
        ("POST", "/clear") => app.folder.as_ref().ok_or(NONE.into()).map(|f| format!("{{\"gone\":{}}}", pile::clear(f)).into_bytes()),
        ("POST", "/brain") => return brain(s, &body),
        _ => return send(&mut s, 404, "text/plain", b"There is nothing here."),
    };
    match out { Ok(b) => send(&mut s, 200, "application/json", &b), Err(e) => send(&mut s, 400, "text/plain; charset=utf-8", e.as_bytes()) }
}
fn send(s: &mut TcpStream, code: u16, kind: &str, b: &[u8]) -> std::io::Result<()> {
    let guard = if kind.starts_with("text/html") { "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\n" } else { "" };
    write!(s, "HTTP/1.1 {code} OK\r\nContent-Type: {kind}\r\nContent-Length: {}\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\n{guard}Connection: close\r\n\r\n", b.len())?;
    s.write_all(b)
}
fn part(ask: &str, k: &str) -> String {
    let v = ask.split('&').find_map(|p| p.strip_prefix(k).and_then(|p| p.strip_prefix('='))).unwrap_or("");
    let (b, mut o, mut i) = (v.as_bytes(), vec![], 0);
    while i < b.len() {
        match (b[i], b.get(i + 1..i + 3).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok())) { (b'%', Some(x)) => { o.push(x); i += 3 } (b'+', _) => { o.push(b' '); i += 1 } (c, _) => { o.push(c); i += 1 } }
    }
    String::from_utf8_lossy(&o).into_owned()
}

// ---- The compiler ----

const NONE: &str = "No project is open. Start with: onyx-rattle FOLDER";
/// Cargo 1.91 and later can build the pieces in one place and leave the programs in another.
fn shares() -> bool { version("cargo").and_then(|v| { let mut n = v.split(' ').nth(1)?.split('.'); Some((n.next()?.parse::<u32>().ok()?, n.next()?.parse::<u32>().ok()?)) }).is_some_and(|v| v >= (1, 91)) }

fn version(c: &str) -> Option<String> {
    let o = Command::new(c).arg("--version").stdin(Stdio::null()).output().ok()?;
    if !o.status.success() { return None; }
    Some(String::from_utf8_lossy(&o.stdout).lines().next()?.to_string())
}
/// The folder `rattle/` of the repository, with the compiler built in it. `RATTLE_HOME` names it.
fn rattle() -> Option<PathBuf> {
    let d = PathBuf::from(std::env::var_os("RATTLE_HOME")?);
    (d.join("build/rattle").is_file() && d.join("bazel-bin/library/std/std.rti").is_file()).then_some(d)
}
fn about(app: &App) -> Answer {
    let mut o = String::from("{\"rust\":");
    quote(&mut o, &version("rustc").unwrap_or_default());
    o.push_str(&format!(",\"rattle\":{},\"os\":\"{}\",\"folder\":", rattle().is_some(), std::env::consts::OS));
    quote(&mut o, &app.folder.as_ref().map(|f| f.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()).unwrap_or_default());
    o.push_str(",\"kind\":");
    quote(&mut o, app.folder.as_ref().map(|f| if f.join("Cargo.toml").is_file() { "cargo" } else if f.join("BUILD.bazel").is_file() { "bazel" } else { "" }).unwrap_or(""));
    o.push_str(&format!(",\"shares\":{},\"most\":{},\"pile\":{},\"scraps\":{}", app.shares, app.most, pile::size(&app.home.join("pile")), app.folder.as_ref().map(|f| pile::scraps(f).iter().map(|p| pile::size(p)).sum::<u64>()).unwrap_or(0)));
    o.push_str(",\"home\":");
    quote(&mut o, &app.home.to_string_lossy());
    o.push_str(",\"id\":");
    quote(&mut o, &std::env::current_exe().ok().and_then(|p| std::fs::read(p).ok()).map(|b| signal_id(&b)).unwrap_or_default());
    o.push('}');
    Ok(o.into_bytes())
}
fn go(app: &Arc<App>, what: &str, body: &str) -> Answer {
    let w = |s: &str| s.split(' ').map(String::from).collect::<Vec<_>>();
    if what == "try" || what == "try-rattle" {
        let d = app.home.join("try");
        std::fs::create_dir_all(&d).map_err(|e| e.to_string())?;
        let (src, exe) = (d.join("main.rs"), d.join(if cfg!(windows) { "main.exe" } else { "main" }));
        std::fs::write(&src, body).map_err(|e| e.to_string())?;
        let _ = std::fs::remove_file(&exe);
        let e = exe.to_string_lossy().into_owned();
        if what == "try" { start(app, "rustc main.rs".into(), vec!["rustc".into(), "--edition".into(), "2021".into(), "--color".into(), "never".into(), "-o".into(), e.clone(), "main.rs".into()], Some((d, Some(e))), None); return Ok(b"{}".to_vec()); }
        let r = rattle().ok_or("Rattle isn't built on this computer. It runs on Linux. Set RATTLE_HOME to the rattle folder of the repository.")?;
        let crates = ["core", "os", "access", "heap", "global", "alloc", "std"];
        let mut c = w("build/rattle build --unproved --crate-name main --output"); c.push(e.clone()); c.push("--library-crates".into()); c.push(crates.join(","));
        c.extend(crates.iter().map(|k| format!("{k}=bazel-bin/library/{k}/{k}.rti"))); c.push(format!("main={},core,std", src.display()));
        start(app, "rattle build main".into(), c, Some((r, Some(e))), None);
        return Ok(b"{}".to_vec());
    }
    let f = app.folder.clone().ok_or(NONE)?;
    let c = match (what, f.join("Cargo.toml").is_file()) {
        ("check" | "build" | "test" | "run" | "small-build", true) => {
            let cargo = if what == "small-build" { "build --release" } else { what };
            let pile = app.home.join("pile");
            if app.shares { pile::ready(&pile)?; }
            let c = w(&format!("cargo {cargo} --color never --message-format=json-render-diagnostics"));
            start(app, format!("cargo {cargo}{}", if what == "small-build" { ", as small as it goes" } else { "" }), c, Some((f, None)), Some((pile, what == "small-build")));
            return Ok(b"{}".to_vec());
        }
        ("build", false) => w("bazel build //..."),
        ("test", false) => w("bazel test //..."),
        _ => return Err("This project can't do that.".into()),
    };
    start(app, c.join(" "), c, Some((f, None)), None);
    Ok(b"{}".to_vec())
}
/// A string in one of cargo's own lines.
fn word(l: &str, k: &str) -> Option<String> {
    let (mut o, mut c) = (String::new(), l.split_once(k)?.1.strip_prefix('"')?.chars());
    loop { match c.next()? { '"' => return Some(o), '\\' => match c.next()? { 'n' => o.push('\n'), 't' => o.push('\t'), x => o.push(x) }, x => o.push(x) } }
}
fn say(app: &App, run: u64, t0: Instant, l: String) {
    let mut v = app.live.lock().unwrap();
    if l.starts_with("{\"reason\":\"") {
        // Cargo says here which pieces it used. They aren't for the screen.
        if v.run == run {
            v.used.extend(pile::marks(&l));
            if l.starts_with("{\"reason\":\"compiler-artifact\"") { if l.contains("\"fresh\":true") { v.fresh += 1 } else { v.made += 1 } }
            if let Some(p) = word(&l, "\"executable\":") { if let Ok(m) = std::fs::metadata(&p) { if !l.contains("custom-build") { v.program = Some((p, m.len())); } } }
        }
        return;
    }
    if v.run == run { if v.lines.len() < 200_000 { v.lines.push((t0.elapsed().as_millis() as u64, l)); } app.bell.notify_all(); }
}
fn pump(app: &Arc<App>, run: u64, t0: Instant, r: impl Read + Send + 'static) -> std::thread::JoinHandle<()> {
    let app = app.clone();
    std::thread::spawn(move || {
        let mut r = BufReader::new(r);
        loop {
            let mut b = vec![];
            // A line that never ends is cut, so that it can't fill the memory.
            match r.by_ref().take(64 << 10).read_until(b'\n', &mut b) { Ok(0) | Err(_) => break, Ok(_) => {} }
            let l = String::from_utf8_lossy(&b);
            let l = l.trim_end_matches(['\n', '\r']);
            say(&app, run, t0, l.rsplit('\r').next().unwrap_or(l).to_string());
        }
    })
}
fn spawn(c: &[String], d: Option<&Path>, pile: Option<&Path>, tiny: bool) -> std::io::Result<Child> {
    let mut k = Command::new(&c[0]);
    k.args(&c[1..]).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    if let Some(d) = d { k.current_dir(d); }
    if let Some(p) = pile { k.env("CARGO_BUILD_BUILD_DIR", p); }
    if tiny { k.env("CARGO_PROFILE_RELEASE_OPT_LEVEL", "z").env("CARGO_PROFILE_RELEASE_LTO", "true").env("CARGO_PROFILE_RELEASE_CODEGEN_UNITS", "1").env("CARGO_PROFILE_RELEASE_STRIP", "symbols"); }
    #[cfg(unix)] { use std::os::unix::process::CommandExt; k.process_group(0); }
    k.spawn()
}
/// Starts a command. If `then` names a program, that is run once the command has worked.
fn start(app: &Arc<App>, name: String, c: Vec<String>, at: Option<(PathBuf, Option<String>)>, cargo: Option<(PathBuf, bool)>) {
    stop(app);
    let (run, app, t0) = { let mut v = app.live.lock().unwrap(); let run = v.run + 1; *v = Live { run, busy: true, name, ..Live::default() }; app.bell.notify_all(); (run, app.clone(), Instant::now()) };
    std::thread::spawn(move || {
        let (d, then) = at.map(|(d, t)| (Some(d), t)).unwrap_or((None, None));
        let mut todo = vec![c];
        if let Some(t) = then { todo.push(vec![t]); }
        let mut code = 0;
        for (i, c) in todo.iter().enumerate() {
            if i > 0 { say(&app, run, t0, "== it runs".into()); }
            code = match spawn(c, d.as_deref(), cargo.as_ref().filter(|_| app.shares).map(|c| c.0.as_path()), cargo.as_ref().is_some_and(|c| c.1)) {
                Err(e) => { say(&app, run, t0, format!("error: `{}` didn't start: {e}", c[0])); 127 }
                Ok(mut k) => {
                    let mine = { let mut v = app.live.lock().unwrap(); if v.run == run && !v.stop { v.pid = k.id(); true } else { false } };
                    if !mine { let _ = k.kill(); }
                    let p = [k.stdout.take().map(|o| pump(&app, run, t0, o)), k.stderr.take().map(|o| pump(&app, run, t0, o))];
                    for p in p.into_iter().flatten() { let _ = p.join(); }
                    let r = k.wait().ok().and_then(|s| s.code()).unwrap_or(-1);
                    { let mut v = app.live.lock().unwrap(); if v.run == run { v.pid = 0; } }
                    r
                }
            };
            if code != 0 { break; }
        }
        if let Some((pile, _)) = &cargo {
            let (used, fresh, made, program) = { let mut v = app.live.lock().unwrap(); if v.run != run { return; } (std::mem::take(&mut v.used), v.fresh, v.made, v.program.take()) };
            let s = if app.shares { pile::sweep(pile, &used, app.most) } else { pile::Swept::default() };
            let mut o = format!("{{\"fresh\":{fresh},\"made\":{made},\"gone\":{},\"size\":{},\"most\":{},\"shares\":{}", s.gone, s.size, app.most, app.shares);
            if let Some((p, n)) = program { o.push_str(&format!(",\"bytes\":{n},\"program\":")); quote(&mut o, &p); }
            o.push('}');
            let mut v = app.live.lock().unwrap();
            if v.run == run { v.pile = Some(o); }
        }
        let mut v = app.live.lock().unwrap();
        if v.run == run { v.busy = false; v.code = Some(code); app.bell.notify_all(); }
    });
}
fn stop(app: &App) {
    let pid = { let mut v = app.live.lock().unwrap(); v.stop = true; std::mem::take(&mut v.pid) };
    // The command was started as the head of its own group, so this reaches what it started too, and nothing else.
    if pid > 1 { let _ = Command::new("kill").args(["-TERM", "--", &format!("-{pid}")]).stderr(Stdio::null()).status(); }
}
fn live(app: &App, mut s: TcpStream) -> std::io::Result<()> {
    s.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n")?;
    let (mut run, mut at, mut told) = (u64::MAX, 0, false);
    loop {
        let mut o = String::new();
        {
            let mut v = app.live.lock().unwrap();
            if v.run == run && v.lines.len() == at && (v.busy || told) { v = app.bell.wait_timeout(v, Duration::from_secs(10)).unwrap().0; }
            if v.run != run && v.run > 0 { (run, at, told) = (v.run, 0, false); o.push_str("event: start\ndata: "); quote(&mut o, &v.name); o.push_str("\n\n"); }
            for (t, l) in v.lines.iter().skip(at).take(400) { o.push_str(&format!("data: [{t},")); quote(&mut o, l); o.push_str("]\n\n"); at += 1; }
            if v.run == run && !v.busy && at == v.lines.len() && !told { told = true; if let Some(p) = &v.pile { o.push_str(&format!("event: pile\ndata: {p}\n\n")); } o.push_str(&format!("event: stop\ndata: {}\n\n", v.code.unwrap_or(-1))); }
        }
        if o.is_empty() { o.push_str(": still here\n\n"); std::thread::sleep(Duration::from_millis(60)); }
        s.write_all(o.as_bytes())?;
    }
}
/// The lines of a file of the open project or of the trial folder, to show the place of an error.
fn code(app: &App, n: &str) -> Answer {
    for d in [app.folder.clone(), Some(app.home.join("try"))].into_iter().flatten() {
        let (Ok(d), Ok(f)) = (std::fs::canonicalize(&d), std::fs::canonicalize(d.join(n))) else { continue };
        if f.starts_with(&d) && f.is_file() && f.metadata().map(|m| m.len() < BIGGEST as u64).unwrap_or(false) { return std::fs::read(&f).map_err(|e| e.to_string()); }
    }
    Err("That file isn't in the open project.".into())
}

// ---- Spore size: a whole project in one small file ----

/// Written beside the old one and then moved over it, so that a crash leaves one of the two whole.
fn put(f: &Path, b: &[u8]) -> Result<(), String> {
    let t = f.with_file_name(format!(".{}.new", f.file_name().unwrap_or_default().to_string_lossy()));
    std::fs::File::create(&t).and_then(|mut x| { x.write_all(b)?; x.sync_data() }).and_then(|_| std::fs::rename(&t, f)).map_err(|e| format!("It isn't saved: {e}"))
}
/// What goes in: every plain file but what a build made, hidden ones and anything that looks like a secret.
fn gather(at: &Path, f: &Path, v: &mut Vec<File>, left: &mut Vec<String>, size: &mut u64) -> Result<(), String> {
    let mut l: Vec<_> = std::fs::read_dir(f).map_err(|e| format!("{}: {e}", f.display()))?.flatten().map(|e| e.path()).collect();
    l.sort();
    for p in l {
        let n = p.file_name().unwrap_or_default().to_string_lossy().into_owned();
        let name = p.strip_prefix(at).unwrap_or(&p).to_string_lossy().replace('\\', "/");
        let m = std::fs::symlink_metadata(&p).map_err(|e| format!("{name}: {e}"))?;
        let low = n.to_ascii_lowercase();
        let secret = [".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"].iter().any(|e| low.ends_with(e)) || low.starts_with("id_rsa") || low.starts_with("id_ed25519") || low.contains("credentials") || low.starts_with("secret");
        if m.is_symlink() || secret || (n.starts_with('.') && n != ".cargo") || n.ends_with(SMALL) || (m.is_dir() && (n == "node_modules" || n == "target" || p.join("CACHEDIR.TAG").is_file())) { left.push(name); continue; }
        if m.is_dir() { gather(at, &p, v, left, size)?; continue; }
        if !m.is_file() { left.push(name); continue; }
        *size += m.len();
        if *size > MOST as u64 { return Err("That's more than 512 MB of files. Spore size is for code.".into()); }
        #[cfg(unix)] let run = { use std::os::unix::fs::PermissionsExt; m.permissions().mode() & 0o100 != 0 };
        #[cfg(not(unix))] let run = false;
        v.push(File { name, run, data: std::fs::read(&p).map_err(|e| e.to_string())? });
    }
    Ok(())
}
const SMALL: &str = "-small.tar.bz2";
const MOST: usize = 512 << 20;
struct Packed { at: PathBuf, files: usize, before: u64, after: usize, left: Vec<String>, id: String }
fn small(f: &Path, to: &Path) -> Result<Packed, String> {
    let (mut v, mut left, mut before) = (vec![], vec![], 0);
    gather(f, f, &mut v, &mut left, &mut before)?;
    if v.is_empty() { return Err("There are no files in there to pack.".into()); }
    let files = v.len();
    let was: std::collections::BTreeMap<String, (bool, [u8; 32])> = v.iter().map(|f| (f.name.clone(), (f.run, sha256(&f.data)))).collect();
    let b = pack(v);
    // It isn't done until it has been opened again and every file is the same.
    let back: std::collections::BTreeMap<_, _> = unpack(&b, usize::MAX)?.into_iter().map(|f| (f.name, (f.run, sha256(&f.data)))).collect();
    if back != was { return Err("It didn't come back the same, so nothing was saved.".into()); }
    let name = f.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or("code".into());
    std::fs::create_dir_all(to).map_err(|e| e.to_string())?;
    let at = to.join(name + SMALL);
    put(&at, &b)?;
    Ok(Packed { at, files, before, after: b.len(), left, id: signal_id(&b) })
}
fn small_page(app: &App) -> Answer {
    let p = small(app.folder.as_ref().ok_or(NONE)?, &app.home.join("small"))?;
    let mut o = format!("{{\"files\":{},\"before\":{},\"after\":{},\"id\":\"{}\",\"at\":", p.files, p.before, p.after, p.id);
    quote(&mut o, &p.at.to_string_lossy());
    o.push_str(",\"left\":[");
    for (i, l) in p.left.iter().enumerate() { if i > 0 { o.push(','); } quote(&mut o, l); }
    o.push_str("]}");
    Ok(o.into_bytes())
}
/// Opens a small file as a project, in a folder named after what is in it. The one already open there is used again.
fn opened(f: &Path, home: &Path) -> Result<PathBuf, String> {
    let b = std::fs::read(f).map_err(|e| e.to_string())?;
    let n = f.file_name().unwrap_or_default().to_string_lossy();
    let n = n.strip_suffix(SMALL).or(n.strip_suffix(".tar.bz2")).ok_or("I open a folder, or a .tar.bz2 file.")?;
    let d = home.join("open").join(&signal_id(&b)[3..15]).join(n);
    if d.is_dir() { return Ok(d); }
    let v = unpack(&b, MOST)?;
    let new = d.with_file_name(format!(".{n}.new"));
    let _ = std::fs::remove_dir_all(&new);
    for f in v {
        let p = new.join(&f.name);
        std::fs::create_dir_all(p.parent().unwrap_or(&new)).and_then(|_| std::fs::write(&p, &f.data)).map_err(|e| format!("{}: {e}", f.name))?;
        #[cfg(unix)] if f.run { use std::os::unix::fs::PermissionsExt; let _ = std::fs::set_permissions(&p, std::fs::Permissions::from_mode(0o755)); }
    }
    std::fs::rename(&new, &d).map_err(|e| e.to_string())?;
    Ok(d)
}
fn mb(n: u64) -> String { match n { 0..1000 => format!("{n} bytes"), 1000..1_000_000 => format!("{} KB", n / 1000), 1_000_000..1_000_000_000 => format!("{:.1} MB", n as f64 / 1e6), _ => format!("{:.1} GB", n as f64 / 1e9) } }

// ---- The brain ----

/// Only a brain on this computer or in this house: the address has to be a private one.
fn near(ip: &IpAddr) -> bool {
    match ip { IpAddr::V4(a) => a.is_loopback() || a.is_private(), IpAddr::V6(a) => a.is_loopback() || (a.segments()[0] & 0xfe00) == 0xfc00 }
}
/// The body is the address, the path and the key, each on its own line, and then what to send.
fn brain(mut s: TcpStream, body: &str) -> std::io::Result<()> {
    let mut p = body.splitn(4, '\n');
    let (at, path, key, msg) = (p.next().unwrap_or("").trim(), p.next().unwrap_or(""), p.next().unwrap_or("").trim(), p.next().unwrap_or(""));
    let no = |s: &mut TcpStream, m: &str| send(s, 400, "text/plain; charset=utf-8", m.as_bytes());
    if !["/v1/models", "/v1/chat/completions"].contains(&path) || key.contains(|c: char| c.is_control()) { return no(&mut s, "I don't know that question."); }
    let Some(h) = at.strip_prefix("http://").map(|h| h.trim_end_matches('/').trim_end_matches("/v1")) else { return no(&mut s, "The address starts with http:// and is on this computer or in this house.") };
    if h.contains(|c: char| c.is_control() || " /@?#".contains(c)) { return no(&mut s, "That address doesn't look right. Try http://127.0.0.1:11434"); }
    let hp = if h.rsplit(':').next().is_some_and(|p| p.parse::<u16>().is_ok()) && h.contains(':') { h.to_string() } else { format!("{h}:80") };
    let Some(a) = hp.to_socket_addrs().ok().and_then(|mut a| a.find(|a| near(&a.ip()))) else { return no(&mut s, "That isn't a brain on this computer or in this house, so I didn't call it.") };
    let Ok(mut b) = TcpStream::connect_timeout(&a, Duration::from_secs(4)) else { return no(&mut s, "Nobody answered there. Is your brain running?") };
    b.set_read_timeout(Some(Duration::from_secs(600)))?;
    let auth = if key.is_empty() { String::new() } else { format!("Authorization: Bearer {key}\r\n") };
    if path == "/v1/models" { write!(b, "GET {path} HTTP/1.0\r\nHost: {h}\r\n{auth}Connection: close\r\n\r\n")?; }
    else { write!(b, "POST {path} HTTP/1.0\r\nHost: {h}\r\n{auth}Content-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", msg.len())?; b.write_all(msg.as_bytes())?; }
    let mut r = BufReader::new(b);
    let mut l = String::new();
    r.by_ref().take(8 << 10).read_line(&mut l)?;
    let code: u16 = l.split(' ').nth(1).and_then(|c| c.parse().ok()).unwrap_or(502);
    let mut pieces = false;
    loop { let mut l = String::new(); if r.by_ref().take(8 << 10).read_line(&mut l)? == 0 || l.trim().is_empty() { break; } let l = l.to_ascii_lowercase(); if l.starts_with("transfer-encoding:") && l.contains("chunked") { pieces = true; } }
    write!(s, "HTTP/1.1 {code} OK\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n")?;
    let mut buf = [0u8; 4096];
    if !pieces { loop { let n = r.read(&mut buf)?; if n == 0 { return Ok(()); } s.write_all(&buf[..n])?; } }
    loop {
        let mut l = String::new();
        if r.by_ref().take(64).read_line(&mut l)? == 0 { return Ok(()); }
        let mut left = usize::from_str_radix(l.trim().split(';').next().unwrap_or(""), 16).unwrap_or(0);
        if left == 0 { return Ok(()); }
        while left > 0 { let k = left.min(buf.len()); let n = r.read(&mut buf[..k])?; if n == 0 { return Ok(()); } s.write_all(&buf[..n])?; left -= n; }
        let mut e = [0u8; 2]; r.read_exact(&mut e)?;
    }
}
