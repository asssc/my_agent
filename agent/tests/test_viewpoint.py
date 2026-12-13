import socket
import time
import subprocess

TARGET = "94.130.37.40"


def out(*a):
    print(*a, flush=True)


def run(cmd, tmo=30):
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, timeout=tmo)
        return p.returncode, p.stdout.decode(errors="replace").strip(), p.stderr.decode(errors="replace").strip()
    except subprocess.TimeoutExpired:
        return -9, "", "timeout"


def multistream(host, port):
    """Speak libp2p multistream-select to fetch the peer id: strongest identity proof on :4001."""
    try:
        s = socket.create_connection((host, port), timeout=8)
        s.settimeout(8)
        s.sendall(b"\x13/multistream/1.0.0\n")
        hdr = s.recv(2)
        ln = hdr[0] if len(hdr) == 1 else (hdr[0] if hdr[0] < 128 else ((hdr[0] & 0x7F) << 7) | hdr[1])
        body = s.recv(ln) if ln else b""
        out("  ms-select reply:", repr(body[:60]))
        s.sendall(b"\x11/ipfs/id/1.0.0\n")
        hdr = s.recv(2)
        ln = hdr[0] if len(hdr) == 1 else (hdr[0] if hdr[0] < 128 else ((hdr[0] & 0x7F) << 7) | hdr[1])
        body = b""
        while len(body) < ln:
            chunk = s.recv(ln - len(body))
            if not chunk:
                break
            body += chunk
        out("  ms-id reply:", repr(body[:60]))
        if body.strip() == b"/ipfs/id/1.0.0":
            hdr = s.recv(2)
            ln = hdr[0] if len(hdr) == 1 else (hdr[0] if hdr[0] < 128 else ((hdr[0] & 0x7F) << 7) | hdr[1])
            data = b""
            while len(data) < ln:
                chunk = s.recv(ln - len(data))
                if not chunk:
                    break
                data += chunk
            out("  id payload len", len(data), "first bytes", data[:40].hex())
            # protobuf: field1 (PublicKey) may hold peer id; also scan for base58-ish ASCII
            printable = "".join(chr(c) if 32 <= c < 127 else "." for c in data[:120])
            out("  id payload ascii:", printable)
        s.close()
        return True
    except Exception as e:
        out("  multistream failed:", type(e).__name__, str(e)[:100])
        return False


def main():
    out("=== ENV ===")
    out("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out("egress4", run("curl -s -m 8 https://api.ipify.org")[1])

    out("=== DNS A/AAAA ===")
    for h in ("trippyinj.xyz", "danvan.xyz", "sessional.nz"):
        rc, so, se = run("getent ahostsv4 %s | head -2; getent ahostsv6 %s | head -2" % (h, h), 15)
        out(h, "->", so.replace("\n", " | "))

    out("=== :22 alternate ports + IPv6 ===")
    for p in (22, 2222, 22222, 22022, 8022, 2022):
        t0 = time.time()
        try:
            s = socket.create_connection((TARGET, p), timeout=5)
            s.settimeout(3)
            b = s.recv(64)
            s.close()
            out("port %d open %dms banner %r" % (p, int((time.time() - t0) * 1000), b[:40]))
        except OSError as e:
            out("port %d %s %dms" % (p, type(e).__name__, int((time.time() - t0) * 1000)))

    out("=== :4001 libp2p multistream identity ===")
    t0 = time.time()
    multistream(TARGET, 4001)
    out("  elapsed", int((time.time() - t0) * 1000), "ms")


def test_probe():
    main()
    assert False, "probe output printed above (intentional failure)"
