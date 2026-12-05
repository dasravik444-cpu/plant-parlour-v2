"""The tablet's fallback for failing name lookups (DNS over HTTPS by IP address)."""
import socket

from leadgen import netfix


def test_failed_lookups_are_answered_over_https_and_cached(monkeypatch):
    calls = []
    real = socket.getaddrinfo

    def flaky(host, port, family=0, type=0, proto=0, flags=0):
        if host == "oauth2.googleapis.com":
            raise socket.gaierror(-3, "Temporary failure in name resolution")
        return real(host, port, family, type, proto, flags)
    monkeypatch.setattr(socket, "getaddrinfo", flaky)
    monkeypatch.setattr(socket, "_pp_dns_fallback", False, raising=False)
    monkeypatch.setattr(netfix, "_CACHE", {})
    assert netfix.install(lambda h: calls.append(h) or ["142.250.183.10"]) is False      # not on the tablet: nothing
    monkeypatch.setenv("PP_FIX_DNS", "1")
    assert netfix.install(lambda h: calls.append(h) or ["142.250.183.10"]) is True
    out = socket.getaddrinfo("oauth2.googleapis.com", 443, type=socket.SOCK_STREAM)
    assert out[0][4][0] == "142.250.183.10" and calls == ["oauth2.googleapis.com"]
    socket.getaddrinfo("oauth2.googleapis.com", 443)                                  # second time: from the cache
    assert calls == ["oauth2.googleapis.com"]
    assert socket.getaddrinfo("127.0.0.1", 80)                                         # normal lookups untouched


def test_no_answer_keeps_the_original_error(monkeypatch):
    def down(host, port, family=0, type=0, proto=0, flags=0):
        if flags & socket.AI_NUMERICHOST:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (host, port))]
        raise socket.gaierror(-3, "Temporary failure in name resolution")
    monkeypatch.setattr(socket, "getaddrinfo", down)
    monkeypatch.setattr(socket, "_pp_dns_fallback", False, raising=False)
    monkeypatch.setattr(netfix, "_CACHE", {})
    monkeypatch.setenv("PP_FIX_DNS", "1")
    netfix.install(lambda h: [])
    try:
        socket.getaddrinfo("smtp.gmail.com", 587)
        raise AssertionError("should have failed")
    except socket.gaierror as exc:
        assert exc.errno == -3
