# Known problems, in the order to fix them

## The bridge

1. **It hasn't been built with Rattle.** Rattle needs Linux. `.github/workflows/bridge.yml` is a workflow that builds it, tests it, proves the checks, and confirms that it doesn't build without them. Until that has run, every pass of the bridge is a pass of the Python side, over a stand-in in C.
2. **Running out of memory ends Python.** Rattle can't report it to its caller.
3. **Rattle runs only on 64-bit Intel and AMD Linux with AVX2.** So does a bridged library.
4. **Text, tuples, structs and lists of results can't go through.** `inflate`, whose result is a pair, is left out for that.
5. **Limits that name a spec are refused**, unless the library has a function that computes it. `sin`, `cos` and `tan` in `rounding` are left out for that.
6. **An array that is written to is copied twice.** That costs time for large ones.

## The pack

7. **Two versions of a package can't share a process if compiled code asks for both by name**, as numpy's does. `pack` finds this and stops. The fix is to run one of them in a process of its own.
8. **It needs a Python on the machine.** The fix is to put a small one in the file.
9. **A pack with compiled parts is for one system and one Python version.**
10. **Old packs stay in the cache folder** until someone deletes them. A half-written one, from a program that was killed outright, is removed by the next write that comes a day later or more. It needs a `clean` command.
11. **It doesn't download.** Every version has to be on the machine already.
12. **It doesn't search every combination.** It takes the version that suits the most packages, the newest if there is a tie. So it could split a package where an older version of something else would have avoided that.
13. **A package that looks another up in `sys.modules` by name** gets the version that kept the plain name.
14. **Packages installed without a file list** (`RECORD`), such as some of Homebrew's, are passed over.
