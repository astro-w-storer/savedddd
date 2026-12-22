"""Run untrusted Python with no network, no writable files and no new processes.

The child can only reach the library through JSON lines on its stdin/stdout.
"""
import json
import shutil
import subprocess
import threading

TIMEOUT = 15
MAX_CALLS = 200
MAX_OUTPUT = 12000
MAX_LINE = 1 << 20
_slots = threading.Semaphore(4)

BWRAP = [
    "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--cap-drop", "ALL",
    "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
    "--proc", "/proc", "--dev", "/dev", "--remount-ro", "/", "/usr/bin/python3", "-I", "-S", "-c",
]

CHILD = r'''
import io, json, resource as R, sys, traceback
for k, v in ((R.RLIMIT_AS, 512 << 20), (R.RLIMIT_CPU, 5), (R.RLIMIT_FSIZE, 0), (R.RLIMIT_NPROC, 0), (R.RLIMIT_CORE, 0)):
    R.setrlimit(k, (v, v))
_in, _out = sys.stdin, sys.stdout
def _call(name, args, kw):
    _out.write(json.dumps({"call": name, "args": args, "kw": kw}) + "\n"); _out.flush()
    r = json.loads(_in.readline())
    if "error" in r: raise ValueError(r["error"])
    return r["value"]
class _Lib:
    def __getattr__(self, name): return lambda *a, **k: _call(name, a, k)
code = json.loads(_in.readline())
sys.stdout = buf = io.StringIO()
try:
    exec(compile(code, "code", "exec"), {"lib": _Lib(), "__name__": "__main__"})
except BaseException as e:
    if not isinstance(e, SystemExit): buf.write("".join(traceback.format_exception_only(e)))
_out.write(json.dumps({"done": buf.getvalue()[:%d]}) + "\n"); _out.flush()
''' % MAX_OUTPUT


def run(code: str, api: dict) -> str:
    with _slots:
        p = subprocess.Popen([*BWRAP, CHILD], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        timer = threading.Timer(TIMEOUT, p.kill)
        timer.start()
        try:
            def send(x):
                p.stdin.write(json.dumps(x) + "\n")
                p.stdin.flush()
            send(code)
            for _ in range(MAX_CALLS):
                msg = json.loads(p.stdout.readline(MAX_LINE))
                if "done" in msg:
                    return str(msg["done"])[:MAX_OUTPUT] or "The code ran but printed nothing. Use print() to see results."
                name = msg["call"]
                if name not in api:
                    send({"error": f"lib has no {name}. It has {', '.join(api)}."})
                    continue
                try:
                    send({"value": api[name](*msg["args"], **msg["kw"])})
                except ValueError as e:
                    send({"error": str(e)})
                except TypeError as e:
                    send({"error": f"lib.{name} was called the wrong way: {e}"})
            return f"Stopped after {MAX_CALLS} library calls. Call lib.posts() once and filter its results instead."
        except (OSError, ValueError, TypeError, AttributeError):
            return (f"Stopped: the code crashed or went over a limit: {TIMEOUT} seconds, 5 seconds of processor time, 512 MB of memory. "
                    "Try a smaller step.")
        finally:
            timer.cancel()
            p.kill()
            p.wait()
            p.stdin = None
            p.stdout.close()


def works() -> bool:
    """Some systems ship bubblewrap but block it, so try it."""
    return bool(shutil.which("bwrap")) and run("print('ok')", {}).strip() == "ok"
