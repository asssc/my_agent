import socket
import ssl
import time
import subprocess
import hashlib

TARGET = "94.130.37.40"
HOSTS = ["sessional.nz", "www.sessional.nz", "app.sessional.nz", "staging.sessional.nz",
         "app-staging.sessional.nz", "portal"]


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

    out("=== PTR / rDNS ===")
    rc, so, se = run("getent hosts %s" % TARGET, 10)
    out("getent hosts:", so)
    rc, so, se = run("python3 - <<'EOF'\nimport socket\nprint(socket.gethostbyaddr('%s'))\nEOF" % TARGET, 15)
    out("gethostbyaddr:", so[:300])

    out("=== :80 Host routing for sessional family ===")
    for h in HOSTS:
        rc, so, se = run("curl -sS -m 8 -o /dev/null -w 'code=%%{http_code} redir=%%{redirect_url} size=%%{size_download}' -H 'Host: %s' http://%s/" % (h, TARGET), 12)
        if so:
            out("H80", h, so, "|", se[:80])
        else:
            out("H80", h, "ERR", se[:120])

    out("=== :443 SNI + mTLS test for sessional family ===")
    for h in HOSTS:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((TARGET, 443), timeout=8) as s:
                with ctx.wrap_socket(s, server_hostname=h) as ss:
                    der = ss.getpeercert(binary_form=True)
                    c = ss.getpeercert()
                    out("SNI %s OK cn=%r issuer_cn=%r fp=%s" % (h, c.get("subject"), c.get("issuer"), hashlib.sha256(der).hexdigest()[:16]))
                    out("   SAN", str(c.get("subjectAltName"))[:400])
        except ssl.SSLCertVerificationError as e:
            out("SNI %s CERTVERIFY %s" % (h, str(e)[:140]))
        except Exception as e:
            out("SNI %s FAIL %s %s" % (h, type(e).__name__, str(e)[:140]))

    out("=== :443 real GET attempt (will reveal if mTLS is per-router) ===")
    for h in HOSTS:
        rc, so, se = run("curl -sS -m 10 --resolve %s:443:%s -o /tmp/o.txt -w 'code=%%{http_code} size=%%{size_download}' https://%s/ ; echo; head -c 250 /tmp/o.txt" % (h, TARGET, h), 20)
        out("GET443", h, "=>", (so or se)[:400].replace("\n", " "))

    out("=== reverse: what does 94 answer without any Host (TLS no-SNI)? ===")
    rc, so, se = run("echo | timeout 12 openssl s_client -connect %s:443 -noservername 2>&1 | grep -E 'subject=|issuer=|alert|Verify return|Protocol:' | head -8" % TARGET, 20)
    out(so[:600])


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
