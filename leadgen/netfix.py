"""A second way to look up internet names on the tablet.

Inside the tablet's Ubuntu, name lookups go to a DNS server over plain UDP. On some home and mobile networks those
lookups fail now and then ("Temporary failure in name resolution"), and a job that needs Gmail or the Google Sheet
then fails although the internet works. When a normal lookup fails, this asks Cloudflare's or Google's DNS over HTTPS
instead - by IP address, so no lookup is needed to reach them - and remembers the answer for a while.

Only on the tablet (PP_FIX_DNS=1, set by scripts/tablet/lib.sh); everywhere else nothing changes.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import ssl
import time

_CACHE: dict[str, tuple[float, list[str]]] = {}
_TTL = 3600
# (server IP, path) - JSON DNS-over-HTTPS endpoints reachable by IP address, IPv4 first, then IPv6
SERVERS = [("1.1.1.1", "/dns-query"), ("8.8.8.8", "/resolve"), ("2606:4700:4700::1111", "/dns-query"),
           ("2001:4860:4860::8888", "/resolve")]


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def doh_lookup(host: str, timeout: float = 8) -> list[str]:
    """IPv4 (then IPv6) addresses of `host` from DNS over HTTPS; [] if no server answered."""
    import http.client

    ctx = ssl.create_default_context()
    for server, path in SERVERS:
        for rtype, code in (("A", 1), ("AAAA", 28)):
            try:
                conn = http.client.HTTPSConnection(server, 443, timeout=timeout, context=ctx)
                conn.request("GET", f"{path}?name={host}&type={rtype}", headers={"accept": "application/dns-json"})
                resp = conn.getresponse()
                data = json.loads(resp.read(200_000).decode("utf-8", "replace")) if resp.status == 200 else {}
                conn.close()
            except (OSError, ValueError, http.client.HTTPException):
                break                                  # this server is unreachable: try the next one
            ips = [a["data"] for a in data.get("Answer") or [] if a.get("type") == code and _is_ip(str(a.get("data")))]
            if ips:
                return ips
    return []


def install(lookup=doh_lookup) -> bool:
    """Wrap socket.getaddrinfo with the fallback (once). Returns True when installed."""
    if os.environ.get("PP_FIX_DNS") != "1" or getattr(socket, "_pp_dns_fallback", False):
        return False
    original = socket.getaddrinfo

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        try:
            return original(host, port, family, type, proto, flags)
        except socket.gaierror:
            name = host.decode() if isinstance(host, bytes) else host
            if not name or _is_ip(name) or name == "localhost":
                raise
            hit = _CACHE.get(name)
            ips = hit[1] if hit and time.time() - hit[0] < _TTL else lookup(name)
            if not ips:
                raise
            _CACHE[name] = (time.time(), ips)
            out = []
            for ip in ips:
                try:
                    out += original(ip, port, family, type, proto, flags | socket.AI_NUMERICHOST)
                except socket.gaierror:
                    continue
            if not out:
                raise
            return out

    socket.getaddrinfo = getaddrinfo
    socket._pp_dns_fallback = True
    return True
