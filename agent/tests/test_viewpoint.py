import socket
import ssl
import time
import subprocess
import hashlib
import json

TARGET = "94.130.37.40"
HOSTS = ["choice.exchange", "www.choice.exchange", "api.choice.exchange", "app.choice.exchange",
         "choice-news.org", "test-pump.trippyinj.xyz", "api.trysprout.fun", "webapp.travelmyth.com",
         "labs.danvan.xyz", "main.danvan.xyz", "fishsafe.danvan.xyz", "sheltercast.danvan.xyz"]


def out(*a):
    print(*a, flush=True)


def run(cmd, tmo=30):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace").strip(), p.stderr.decode(errors="replace").strip()
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1])

    out("=== does 94 hold certs / routes for extra hosts? (TLS SNI + :80 Host) ===")
    for h in HOSTS:
        res = {}
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((TARGET, 443), timeout=7) as s:
                with ctx.wrap_socket(s, server_hostname=h) as ss:
                    c = ss.getpeercert()
                    cn = c.get("subject")
                    ic = str(c.get("issuer"))[-30:]
                    res["sni"] = "OK %r %s" % (cn, ic)
        except ssl.SSLCertVerificationError as e:
            res["sni"] = "selfsigned/verify-fail"
        except Exception as e:
            res["sni"] = "%s" % type(e).__name__
        rc, so, se = run("curl -sS -m 7 -o /dev/null -w 'code=%%{http_code} redir=%%{redirect_url}' -H 'Host: %s' http://%s/" % (h, TARGET), 10)
        res["h80"] = (so or "") + (" " + se[:60] if se else "")
        out("%-26s SNI=%s | :80 %s" % (h, res["sni"], res["h80"]))

    out("=== quick probe of choice-related Host on 94 :80 for route differentiation ===")
    for h in ("api.choice.exchange", "choice.exchange"):
        rc, so, se = run("curl -sS -m 7 -D- -o /dev/null -H 'Host: %s' http://%s/ | tr -d '\\r' | head -8" % (h, TARGET), 10)
        out("HEADERS", h)
        out(so)


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
