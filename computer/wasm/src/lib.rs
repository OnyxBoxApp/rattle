// Built from Onyx Rattle, by Onyx Box. https://onyxsafebox.com. Its Signal IDs are in SIGNAL.txt.
// Copyright (C) 2026 Onyx Box. SPDX-License-Identifier: AGPL-3.0-only, with the additional terms in NOTICE.
//! The reader for the page. The page writes a line into `room`, calls `feed`, and reads the answer at `answer`.
use onyx_core::Reader;
use std::cell::RefCell;
thread_local! { static R: RefCell<(Reader, Vec<u8>, String)> = RefCell::new((Reader::new(), Vec::new(), String::new())); }
#[no_mangle] pub extern "C" fn room(n: usize) -> *mut u8 { R.with(|r| { let r = &mut *r.borrow_mut(); r.1.clear(); r.1.resize(n, 0); r.1.as_mut_ptr() }) }
#[no_mangle] pub extern "C" fn feed(t: f64) -> usize { R.with(|r| { let r = &mut *r.borrow_mut(); r.2.clear(); for l in String::from_utf8_lossy(&r.1).split('\n') { r.0.line(t, l, &mut r.2); } r.2.len() }) }
#[no_mangle] pub extern "C" fn finish() -> usize { R.with(|r| { let r = &mut *r.borrow_mut(); r.2.clear(); r.0.end(&mut r.2); r.2.len() }) }
#[no_mangle] pub extern "C" fn answer() -> *const u8 { R.with(|r| r.borrow().2.as_ptr()) }
#[no_mangle] pub extern "C" fn again() { R.with(|r| r.borrow_mut().0 = Reader::new()) }
/// The Signal ID of what is in `room`.
#[no_mangle] pub extern "C" fn signal() -> usize { R.with(|r| { let r = &mut *r.borrow_mut(); r.2 = onyx_core::signal_id(&r.1); r.2.len() }) }
