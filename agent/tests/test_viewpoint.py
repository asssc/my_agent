import json
import os
import socket
import subprocess
import time
import urllib.request
import ssl

TARGET = os.environ.get("TGT", "94.130.37.40")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def out(*a):
    print(*a, flush=True)


def tcp(host, port, tmo=5.0):
    t0 = time.time()
    try:
        s = socket.create_connection((host, port), timeout=tmo)
        s.close()
        return "open", int((time.time() - t0) * 1000)
    except OSError as e:
        return "closed:%s" % type(e).__name__, int((time.time() - t0) * 1000)


def run(cmd, tmo=60):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"


def http_get(url, tmo=10, data=None, ctype=None, hostheader=None):
    req = urllib.request.Request(url, data=data)
    if ctype:
        req.add_header("Content-Type", ctype)
    if hostheader:
        req.add_header("Host", hostheader)
    req.add_header("User-Agent", UA)
    try:
        with urllib.request.urlopen(req, timeout=tmo) as r:
            return r.status, r.read(3000), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(3000), dict(e.headers)
    except Exception as e:
        return None, str(e).encode(), {}


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1].strip())
    out("target", TARGET)

    out("=== EXTRA PORTS ===")
    for p in (21, 25, 53, 111, 3000, 3001, 3100, 32400, 5000, 5432, 5678, 6379, 6443, 8001,
              8081, 8082, 8443, 8888, 9000, 9090, 9091, 9093, 9443, 10000, 10250, 27017):
        st, ms = tcp(TARGET, p, 4.0)
        if st == "open":
            out("PORT %d %s %dms" % (p, st, ms))

    out("=== HTTP :80 (Host routing) ===")
    for h in ("94.130.37.40", "danvan.xyz", "apps.danvan.xyz", "trippyinj.xyz", "api.trippyinj.xyz", "agent.danvan.xyz"):
        code, body, hd = http_get("http://%s/" % TARGET, 8, hostheader=h)
        out("HOST %s code %s server %r loc %r len %d" % (h, code, hd.get("Server"), hd.get("Location"), len(body)))
        out("  body:", body[:200].decode(errors="replace").replace("\n", " "))

    out("=== TLS 443 SNI ===")
    for sni in ("trippyinj.xyz", "api.trippyinj.xyz", "danvan.xyz", "apps.danvan.xyz", "54.37.130.94.nip.io"):
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((TARGET, 443), timeout=8) as s:
                with ctx.wrap_socket(s, server_hostname=sni) as ss:
                    der = ss.getpeercert(binary_form=True)
                    import hashlib
                    out("SNI %s OK subject=%r issuer=%r fp=%s" % (sni, ss.getpeercert().get("subject"), ss.getpeercert().get("issuer"),
                        hashlib.sha256(der).hexdigest()[:16]))
                    out("  SAN", str(ss.getpeercert().get("subjectAltName"))[:600])
        except Exception as e:
            out("SNI %s FAIL %s %s" % (sni, type(e).__name__, str(e)[:180]))

    out("=== HTTPS :443 Host ===")
    for h in ("trippyinj.xyz", "api.trippyinj.xyz", "danvan.xyz"):
        code, body, hd = http_get("https://%s/" % TARGET, 10, hostheader=h)
        out("GET https HOST %s code %s server %r loc %r len %d" % (h, code, hd.get("Server"), hd.get("Location"), len(body)))
        out("  body:", body[:200].decode(errors="replace").replace("\n", " "))

    out("=== IPFS :4001 kubo ===")
    for path in ("/api/v0/version", "/api/v0/id", "/"):
        code, body, hd = http_get("http://%s:4001%s" % (TARGET, path), 10)
        out("GET %s code %s" % (path, code))
        out(" ", body[:800].decode(errors="replace").replace("\n", " "))

    out("=== DNS from runner ===")
    rc, so, se = run("getent ahosts trippyinj.xyz | head -5; getent ahosts api.trippyinj.xyz | head -3; getent ahosts apps.danvan.xyz | head -3")
    out(so.strip())
    rc, so, se = run("dig +short trippyinj.xyz A; dig +short agent.danvan.xyz A; dig +short 94.130.37.40.in-addr.arpa PTR")
    out("dig:", so.strip()[:600])


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
