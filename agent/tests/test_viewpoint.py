import subprocess
import time
import socket

TARGET = "94.130.37.40"
HOSTS = ["trippyinj.xyz", "www.trippyinj.xyz", "api.trippyinj.xyz", "danvan.xyz", "apps.danvan.xyz", "agent.danvan.xyz"]


def out(*a):
    print(*a, flush=True)


def run(cmd, tmo=40):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace"), int((time.time() - t0) * 1000)
    except subprocess.TimeoutExpired:
        return -9, "", "timeout", tmo * 1000


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1].strip())

    out("=== :22 repeat ===")
    for i in range(3):
        t0 = time.time()
        try:
            s = socket.create_connection((TARGET, 22), timeout=6)
            s.close()
            out("conn%d open %dms" % (i, int((time.time() - t0) * 1000)))
        except OSError as e:
            out("conn%d %s %dms" % (i, type(e).__name__, int((time.time() - t0) * 1000)))
        # also force IPv4 for the same test with bash
        rc, so, se, ms = run("timeout 8 bash -c 'cat < /dev/null > /dev/tcp/%s/22' ; echo rc=$?" % TARGET, 12)
        out("  devtcp rc_out", so.strip(), "err", se.strip()[:80])

    out("=== :80 redirect map (no follow) ===")
    for h in HOSTS:
        rc, so, se, ms = run("curl -sS -m 8 -o /dev/null -w 'code=%%{http_code} redir=%%{redirect_url} size=%%{size_download}' -H 'Host: %s' http://%s/" % (h, TARGET), 12)
        out("H80", h, so.strip(), "|", se.strip()[:100])

    out("=== :443 with proper SNI via --resolve ===")
    for h in HOSTS:
        rc, so, se, ms = run("curl -skS -m 10 --resolve %s:443:%s -o /tmp/b.txt -w 'code=%%{http_code} size=%%{size_download} ssl_verify=%%{ssl_verify_result}' https://%s/ ; echo; head -c 200 /tmp/b.txt" % (h, TARGET, h), 15)
        out("H443", h, "=>", so.strip().replace("\n", " ")[:320], "|err", se.strip()[:120])

    out("=== s_client probe (mTLS?) ===")
    for h in ("trippyinj.xyz", "api.trippyinj.xyz"):
        rc, so, se, ms = run("echo | timeout 15 openssl s_client -connect %s:443 -servername %s -showcerts 2>&1 | grep -E 'subject=|issuer=|Acceptable client certificate CA names|No client certificate CA names|Verify return code|Protocol *:|Cipher *:' | head -12" % (TARGET, h), 25)
        out("SCLIENT", h)
        out(so.strip()[:900])

    out("=== :80 direct, Host=IP ===")
    rc, so, se, ms = run("curl -sS -m 8 -o /dev/null -w 'code=%%{http_code} redir=%%{redirect_url} server=%%header{server}' http://%s/" % TARGET, 12)
    out("H80-ip", so.strip(), "|err", se.strip()[:100])


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
