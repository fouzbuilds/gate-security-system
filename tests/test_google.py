"""Google sign-in: only invited, activated people may enter; the Google e-mail must equal the invited e-mail; Google can never
create accounts or change roles. Google's token endpoint is simulated by a local HTTP server (the real code-exchange
code runs); the live Google service itself cannot be reached from the test environment."""
import base64
import json
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import make_client

import auth
import config
import database
import google_oauth
import mailer
import main

CID = "test-client.apps.googleusercontent.com"


@pytest.fixture(autouse=True)
def _google_on(monkeypatch):
    auth._rl.clear()
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", CID)
    monkeypatch.setattr(config, "GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setattr(config, "PUBLIC_URL", "http://localhost:8000")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: (True, ""))
    google_oauth._states.clear()


def jwt(claims):
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{b({'alg': 'RS256'})}.{b(claims)}.sig"


def good_claims(nonce_value, email="g.user@ul.edu.pk", **over):
    c = {"iss": "https://accounts.google.com", "aud": CID, "exp": time.time() + 600, "nonce": nonce_value,
         "email": email, "email_verified": True, "sub": "google-sub-1", "name": "G User"}
    c.update(over)
    return c


def make_active_user(admin, email, role="Guard", name="G User", password="Gpass#12345"):
    r = admin.post("/api/users/invite", json={"name": name, "email": email, "role": role})
    assert r.status_code == 200, r.text
    link = r.json().get("activation_link")
    if not link:                                                         # mail was "sent": issue a fresh token ourselves
        uid = r.json()["id"]
        link = "/#/activate/" + main._issue_token(uid, "invite", email, role, "test")
    tok = link.split("/#/activate/")[1]
    c = make_client()
    a = c.post("/api/auth/invite/activate", json={"token": tok, "password": password, "confirm_email": email})
    assert a.status_code == 200, a.text
    return r.json()["id"]


def start_flow(client):
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 302
    q = urllib.parse.parse_qs(urllib.parse.urlparse(r.headers["location"]).query)
    return q, r


def run_callback(client, monkeypatch, identity=None, code="auth-code", state_override=None, exc=None):
    q, _ = start_flow(client)
    state = q["state"][0]

    def fake_identity(code_, info, base=""):
        if exc:
            raise exc
        return identity
    monkeypatch.setattr(google_oauth, "identity_from_code", fake_identity)
    return client.get("/api/auth/google/callback", params={"code": code, "state": state_override or state}, follow_redirects=False)


# ---- start ----
def test_start_builds_a_safe_authorization_request():
    c = make_client()
    q, r = start_flow(c)
    assert r.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert q["client_id"] == [CID] and q["response_type"] == ["code"] and q["scope"] == ["openid email profile"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/auth/google/callback"]
    assert q["code_challenge_method"] == ["S256"] and len(q["state"][0]) >= 24 and len(q["nonce"][0]) >= 24
    assert "test-secret" not in r.headers["location"]                      # the client secret never goes to the browser
    cookie = r.headers["set-cookie"].lower()
    assert "ugv_oauth=" in cookie and "httponly" in cookie and "samesite=lax" in cookie


def test_start_when_not_configured_redirects_to_message(admin, monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "")
    r = make_client().get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/#/login/google_off"
    assert make_client().get("/api/auth/providers").json()["google"] is False


# ---- callback decisions ----
def test_uninvited_google_account_is_rejected_and_nothing_is_created(admin, monkeypatch):
    before = len(database.list_users())
    c = make_client()
    r = run_callback(c, monkeypatch, {"email": "stranger@gmail.com", "sub": "s-x", "name": "Stranger"})
    assert r.status_code == 302 and r.headers["location"] == "/#/login/google_not_invited"
    assert len(database.list_users()) == before
    assert c.get("/api/auth/me").status_code == 401


def test_invited_active_user_can_sign_in_and_role_is_not_changed(admin, monkeypatch):
    uid = make_active_user(admin, "g.user@ul.edu.pk", "Guard")
    c = make_client()
    r = run_callback(c, monkeypatch, {"email": "g.user@ul.edu.pk", "sub": "google-sub-1", "name": "Hacker Admin"})
    assert r.status_code == 302 and r.headers["location"] == "/#/"
    me = c.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["role"] == "Guard"            # role from OUR database, never from Google
    u = database.get_user_by_id(uid)
    assert u["google_sub"] == "google-sub-1" and u["role"] == "Guard" and u["full_name"] == "G User"
    assert c.get("/api/users").status_code == 403                             # still not an administrator


def test_pending_invitation_must_be_activated_first(admin, monkeypatch):
    r0 = admin.post("/api/users/invite", json={"name": "Pend Ing", "email": "pending.g@ul.edu.pk", "role": "Guard"})
    assert r0.status_code == 200
    r = run_callback(make_client(), monkeypatch, {"email": "pending.g@ul.edu.pk", "sub": "s-p", "name": "P"})
    assert r.headers["location"] == "/#/login/google_activate_first"


def test_disabled_user_is_rejected(admin, monkeypatch):
    uid = make_active_user(admin, "off.user@ul.edu.pk")
    assert admin.patch(f"/api/users/{uid}", json={"enabled": False}).status_code == 200
    r = run_callback(make_client(), monkeypatch, {"email": "off.user@ul.edu.pk", "sub": "s-off", "name": "Off"})
    assert r.headers["location"] == "/#/login/google_disabled"


def test_google_account_id_is_pinned_after_first_use(admin, monkeypatch):
    make_active_user(admin, "pin.user@ul.edu.pk")
    ok = run_callback(make_client(), monkeypatch, {"email": "pin.user@ul.edu.pk", "sub": "sub-A", "name": "Pin"})
    assert ok.headers["location"] == "/#/"
    other = run_callback(make_client(), monkeypatch, {"email": "pin.user@ul.edu.pk", "sub": "sub-B", "name": "Pin"})   # recycled address
    assert other.headers["location"] == "/#/login/google_mismatch"


def test_one_google_identity_cannot_link_two_accounts(admin, monkeypatch):
    make_active_user(admin, "first.link@ul.edu.pk")
    make_active_user(admin, "second.link@ul.edu.pk")
    assert run_callback(make_client(), monkeypatch, {"email": "first.link@ul.edu.pk", "sub": "same-sub", "name": "x"}).headers["location"] == "/#/"
    r = run_callback(make_client(), monkeypatch, {"email": "second.link@ul.edu.pk", "sub": "same-sub", "name": "x"})
    assert r.headers["location"] == "/#/login/google_mismatch"


def test_state_must_match_cookie_and_is_single_use(admin, monkeypatch):
    make_active_user(admin, "state.user@ul.edu.pk")
    ident = {"email": "state.user@ul.edu.pk", "sub": "s-state", "name": "S"}
    c = make_client()
    r = run_callback(c, monkeypatch, ident, state_override="forged-state")
    assert r.headers["location"] == "/#/login/google_state"
    # replay: a valid state can be used once only
    c2 = make_client()
    q, _ = start_flow(c2)
    st = q["state"][0]
    monkeypatch.setattr(google_oauth, "identity_from_code", lambda *a, **k: ident)
    assert c2.get("/api/auth/google/callback", params={"code": "c", "state": st}, follow_redirects=False).headers["location"] == "/#/"
    assert c2.get("/api/auth/google/callback", params={"code": "c", "state": st}, follow_redirects=False).headers["location"] == "/#/login/google_state"
    # a state without the browser cookie (login CSRF) is refused
    c3 = make_client()
    q3, _ = start_flow(c3)
    c3.cookies.clear()
    assert c3.get("/api/auth/google/callback", params={"code": "c", "state": q3["state"][0]}, follow_redirects=False).headers["location"] == "/#/login/google_state"


def test_google_errors_are_reported_without_signing_in(admin, monkeypatch):
    c = make_client()
    r = run_callback(c, monkeypatch, exc=google_oauth.GoogleAuthError("exchange", "boom"))
    assert r.headers["location"] == "/#/login/google_failed"
    r = run_callback(c, monkeypatch, exc=google_oauth.GoogleAuthError("unverified", "no"))
    assert r.headers["location"] == "/#/login/google_unverified"
    r = c.get("/api/auth/google/callback", params={"error": "access_denied", "state": "x"}, follow_redirects=False)
    assert r.headers["location"] == "/#/login/google_cancelled"
    assert c.get("/api/auth/me").status_code == 401


def test_refusals_are_audited(admin, monkeypatch):
    run_callback(make_client(), monkeypatch, {"email": "audit.me@gmail.com", "sub": "s", "name": "A"})
    rows = admin.get("/api/audit", params={"q": "Google sign-in refused"}).json()
    assert any("not invited" in (r.get("action") or "") or "never invited" in (r.get("action") or "") for r in rows)


# ---- claim validation ----
def test_claims_validation():
    ok = google_oauth.validate_claims(good_claims("n1"), "n1")
    assert ok["email"] == "g.user@ul.edu.pk"
    for over, why in (({"iss": "https://evil.example"}, "issuer"), ({"aud": "other-client"}, "audience"),
                      ({"exp": time.time() - 3600}, "expired"), ({"nonce": "different"}, "nonce"),
                      ({"email": ""}, "email"), ({"sub": ""}, "sub")):
        with pytest.raises(google_oauth.GoogleAuthError):
            google_oauth.validate_claims(good_claims("n1", **over), "n1")
    with pytest.raises(google_oauth.GoogleAuthError) as e:
        google_oauth.validate_claims(good_claims("n1", email_verified=False), "n1")
    assert e.value.code == "unverified"


# ---- real code exchange against a local stand-in for Google's token endpoint ----
class _Token(BaseHTTPRequestHandler):
    seen = {}

    def do_POST(self):
        body = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        _Token.seen = {k: v[0] for k, v in body.items()}
        out = {"access_token": "a", "id_token": jwt(good_claims(_Token.nonce, email="exchange@ul.edu.pk"))}
        if _Token.seen.get("code") == "bad":
            self.send_response(400); self.end_headers(); self.wfile.write(b"{}"); return
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


def test_code_exchange_sends_secret_and_pkce_verifier_server_side(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Token)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(google_oauth, "TOKEN_URL", f"http://127.0.0.1:{srv.server_port}/token")
    try:
        url, state = google_oauth.start("http://localhost:8000")
        info = google_oauth.take_state(state)
        assert google_oauth.take_state(state) is None                      # single use
        _Token.nonce = info["nonce"]
        ident = google_oauth.identity_from_code("good-code", info, "http://localhost:8000")
        assert ident["email"] == "exchange@ul.edu.pk"
        assert _Token.seen["client_secret"] == "test-secret" and _Token.seen["code_verifier"] == info["verifier"]
        assert _Token.seen["grant_type"] == "authorization_code"
        with pytest.raises(google_oauth.GoogleAuthError) as e:
            google_oauth.identity_from_code("bad", info, "http://localhost:8000")
        assert e.value.code == "exchange"
    finally:
        srv.shutdown()


def test_secrets_are_never_in_frontend_files():
    import os
    root = os.path.join(config.BASE_DIR, "frontend")
    for dp, _, files in os.walk(root):
        for f in files:
            if f.endswith((".js", ".html", ".css")):
                txt = open(os.path.join(dp, f), encoding="utf-8").read()
                assert "GOOGLE_CLIENT_SECRET" not in txt and "client_secret" not in txt, f
