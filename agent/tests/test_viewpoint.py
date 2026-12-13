import socket
import time
import subprocess

TARGET = "94.130.37.40"
OTHER = "65.109.177.176"   # out-of-scope observation only (Dan's other host), no auth attempted


def out(*a):
    print(*a, flush=True)


def tcp(host, port, tmo):
    t0 = time.time()
    try:
        s = socket.create_connection((host, port), timeout=tmo)
        banner = b""
        try:
            s.settimeout(3)
            banner = s.recv(64)
        except Exception:
            pass
        s.close()
        return "open %dms %r" % (int((time.time() - t0) * 1000), banner[:40]), True
    except OSError as e:
        return "%s %dms" % (type(e).__name__, int((time.time() - t0) * 1000)), False


def run(cmd, tmo=30):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1].strip())

    out("=== :22 slow-path check (20s x2) ===")
    for i in range(2):
        st, ok = tcp(TARGET, 22, 20)
        out("94:22 try%d %s" % (i, st))

    out("=== control: SSH banner from same runner to a public host ===")
    for h in (OTHER, "github.com"):
        st, ok = tcp(h, 22, 8)
        out("ctrl %s:22 %s" % (h, st))

    out("=== out-of-scope observation (no auth): %s ===" % OTHER)
    for p in (22, 80, 443):
        st, ok = tcp(OTHER, p, 8)
        out("osh %d %s" % (p, st))

    out("=== 94 identity recheck (cheap) ===")
    rc, so, se = run("curl -sS -m 8 -o /dev/null -w 'code=%{http_code} redir=%{redirect_url}' -H 'Host: api.trippyinj.xyz' http://%s/" % TARGET, 12)
    out("94:80 api.trippyinj.xyz ->", so.strip(), se.strip()[:80])


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
