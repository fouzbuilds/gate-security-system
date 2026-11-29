"""Invitation-based accounts: invite -> e-mail link -> activation with a first password, reset links, e-mail sign-in,
token expiry and single use, role control. The e-mail transport is replaced by a recorder (no real SMTP in tests)."""
import re

import pytest
from conftest import ADMIN_PW, make_client

import auth
import database
import mailer
import main


@pytest.fixture(autouse=True)
def _fresh_limits():
    auth._rl.clear()
    yield
    auth._rl.clear()


@pytest.fixture()
def outbox(monkeypatch):
    sent = []

    def fake_send(to, subject, text, html_body):
        sent.append({"to": to, "subject": subject, "text": text, "html": html_body})
        return True, ""
    monkeypatch.setattr(mailer, "send", fake_send)
    return sent


def token_from(mail):
    m = re.search(r"#/(?:activate|reset)/([A-Za-z0-9_\-]+)", mail["text"])
    assert m, mail["text"]
    return m.group(1)


def invite(admin, email, name="Ali Khan", role="Guard"):
    return admin.post("/api/users/invite", json={"name": name, "email": email, "role": role})


def test_invite_requires_admin_and_valid_input(admin, guard, outbox):
    assert make_client().post("/api/users/invite", json={"name": "A B", "email": "a@b.pk", "role": "Guard"}).status_code == 401
    assert guard.post("/api/users/invite", json={"name": "A B", "email": "a@b.pk", "role": "Guard"}).status_code == 403
    assert invite(admin, "not-an-email").status_code == 400
    assert invite(admin, "someone@localhost").status_code == 400
    assert admin.post("/api/users/invite", json={"name": "A B", "email": "ok@ul.edu.pk", "role": "Root"}).status_code == 422
    assert not outbox


def test_full_invitation_flow(admin, outbox):
    r = invite(admin, "Ali.Khan@UL.edu.pk")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email_sent"] is True and "activation_link" not in body            # link only exposed when mail failed
    mail = outbox[-1]
    assert mail["to"] == "ali.khan@ul.edu.pk"
    assert "Security Guard" in mail["text"] and "University of Layyah" in mail["html"] and "cid:ullogo" in mail["html"]
    tok = token_from(mail)
    # the database stores only a hash of the token
    with database.get_conn() as c:
        assert c.execute("SELECT COUNT(*) n FROM invitations WHERE token_hash=?", (tok,)).fetchone()["n"] == 0
        assert c.execute("SELECT COUNT(*) n FROM invitations WHERE token_hash=?", (auth.hash_token(tok),)).fetchone()["n"] == 1

    pub = make_client()
    v = pub.post("/api/auth/invite/verify", json={"token": tok})
    assert v.status_code == 200 and v.json()["email"] == "ali.khan@ul.edu.pk" and v.json()["role"] == "Guard"
    assert pub.post("/api/auth/invite/verify", json={"token": "x" * 43}).status_code == 400

    # pending user cannot sign in, not even with the e-mail address
    assert pub.post("/api/auth/login", json={"username": "ali.khan@ul.edu.pk", "password": "anything1"}).status_code == 401

    bad = pub.post("/api/auth/invite/activate", json={"token": tok, "password": "Str0ng#Pass", "confirm_email": "other@ul.edu.pk"})
    assert bad.status_code == 400 and "does not match" in bad.json()["detail"]
    weak = pub.post("/api/auth/invite/activate", json={"token": tok, "password": "short", "confirm_email": "ali.khan@ul.edu.pk"})
    assert weak.status_code == 400
    ok = pub.post("/api/auth/invite/activate", json={"token": tok, "password": "Str0ng#Pass", "confirm_email": "ALI.KHAN@ul.edu.pk"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["role"] == "Guard" and ok.json()["must_change_password"] is False
    assert pub.get("/api/auth/me").status_code == 200                                # signed in by the activation

    # the same link can never be used again
    again = make_client().post("/api/auth/invite/activate", json={"token": tok, "password": "Other#Pass9", "confirm_email": "ali.khan@ul.edu.pk"})
    assert again.status_code == 400
    assert make_client().post("/api/auth/invite/verify", json={"token": tok}).status_code == 400

    # normal password sign-in now works with the e-mail address and with the generated user name
    for ident in ("ali.khan@ul.edu.pk", "ali.khan"):
        assert make_client().post("/api/auth/login", json={"username": ident, "password": "Str0ng#Pass"}).status_code == 200
    u = [x for x in admin.get("/api/users").json() if x["email"] == "ali.khan@ul.edu.pk"][0]
    assert u["status"] == "active" and u["role"] == "Guard" and u["full_name"] == "Ali Khan"


def test_duplicate_email_rejected_and_role_is_the_invited_one(admin, outbox):
    assert invite(admin, "boss@ul.edu.pk", "Boss", "Admin").status_code == 200
    assert invite(admin, "BOSS@ul.edu.pk", "Boss Two", "Guard").status_code == 400
    tok = token_from(outbox[-1])
    pub = make_client()
    r = pub.post("/api/auth/invite/activate", json={"token": tok, "password": "Boss#Pass12", "confirm_email": "boss@ul.edu.pk"})
    assert r.json()["role"] == "Admin"


def test_expired_and_resent_tokens(admin, outbox):
    uid = invite(admin, "late@ul.edu.pk", "Late User").json()["id"]
    old = token_from(outbox[-1])
    assert admin.post(f"/api/users/{uid}/resend-invite").status_code == 200
    new = token_from(outbox[-1])
    assert new != old
    pub = make_client()
    assert pub.post("/api/auth/invite/verify", json={"token": old}).status_code == 400          # re-sending revokes the old link
    assert pub.post("/api/auth/invite/verify", json={"token": new}).status_code == 200
    with database.get_conn() as c:                                                                 # now let it expire
        c.execute("UPDATE invitations SET expires_at=? WHERE token_hash=?", (database.now_ms() - 1000, auth.hash_token(new)))
    assert pub.post("/api/auth/invite/verify", json={"token": new}).status_code == 400
    r = pub.post("/api/auth/invite/activate", json={"token": new, "password": "Late#Pass123", "confirm_email": "late@ul.edu.pk"})
    assert r.status_code == 400
    listed = [u for u in admin.get("/api/users").json() if u["id"] == uid][0]
    assert listed["status"] == "invited" and listed["invite_expired"] is True


def test_mail_failure_returns_link_for_the_admin(admin, monkeypatch):
    monkeypatch.setattr(mailer, "send", lambda *a, **k: (False, "SMTP is not configured"))
    r = invite(admin, "nomail@ul.edu.pk", "No Mail")
    assert r.status_code == 200
    j = r.json()
    assert j["email_sent"] is False and "/#/activate/" in j["activation_link"] and "SMTP" in j["email_error"]


def test_cancel_invitation_kills_the_link(admin, outbox):
    uid = invite(admin, "gone@ul.edu.pk", "Gone Soon").json()["id"]
    tok = token_from(outbox[-1])
    assert admin.delete(f"/api/users/{uid}").status_code == 200
    assert make_client().post("/api/auth/invite/verify", json={"token": tok}).status_code == 400


def test_invited_admin_does_not_count_as_available_admin(admin, outbox):
    n = database.count_enabled_admins()
    invite(admin, "pending.admin@ul.edu.pk", "Pending Admin", "Admin")
    assert database.count_enabled_admins() == n


def test_resend_only_for_pending_accounts(admin, outbox):
    me = [u for u in admin.get("/api/users").json() if u["username"] == "admin"][0]
    assert admin.post(f"/api/users/{me['id']}/resend-invite").status_code == 400
    assert admin.post("/api/users/99999/resend-invite").status_code == 404


def test_forgot_password_is_generic_and_reset_works_once(admin, outbox):
    invite(admin, "reset.me@ul.edu.pk", "Reset Me")
    tok = token_from(outbox[-1])
    pub = make_client()
    pub.post("/api/auth/invite/activate", json={"token": tok, "password": "First#Pass12", "confirm_email": "reset.me@ul.edu.pk"})
    n = len(outbox)
    a = make_client().post("/api/auth/forgot", json={"email": "nobody@ul.edu.pk"})
    b = make_client().post("/api/auth/forgot", json={"email": "reset.me@ul.edu.pk"})
    assert a.status_code == b.status_code == 200 and a.json() == b.json()           # no account enumeration
    assert len(outbox) == n + 1 and outbox[-1]["to"] == "reset.me@ul.edu.pk"
    rt = token_from(outbox[-1])
    c = make_client()
    assert c.post("/api/auth/reset/verify", json={"token": rt}).status_code == 200
    assert c.post("/api/auth/reset", json={"token": rt, "password": "weak"}).status_code == 400
    ok = c.post("/api/auth/reset", json={"token": rt, "password": "Second#Pass12"})
    assert ok.status_code == 200
    assert make_client().post("/api/auth/reset", json={"token": rt, "password": "Third#Pass123"}).status_code == 400
    assert pub.get("/api/auth/me").status_code == 401                                # older sessions were signed out
    assert make_client().post("/api/auth/login", json={"username": "reset.me@ul.edu.pk", "password": "Second#Pass12"}).status_code == 200
    # an invitation token cannot be used as a reset token and vice versa
    assert c.post("/api/auth/reset/verify", json={"token": tok}).status_code == 400


def test_forgot_is_rate_limited_without_leaking(admin, outbox):
    codes = {make_client().post("/api/auth/forgot", json={"email": "spam@ul.edu.pk"}).status_code for _ in range(15)}
    assert codes == {200}


def test_pending_user_gets_no_reset_mail(admin, outbox):
    invite(admin, "notyet@ul.edu.pk", "Not Yet")
    n = len(outbox)
    make_client().post("/api/auth/forgot", json={"email": "notyet@ul.edu.pk"})
    assert len(outbox) == n


def test_admin_can_change_email_and_it_resets_google_link(admin, outbox):
    uid = invite(admin, "mover@ul.edu.pk", "Mover").json()["id"]
    tok = token_from(outbox[-1])
    make_client().post("/api/auth/invite/activate", json={"token": tok, "password": "Move#Pass123", "confirm_email": "mover@ul.edu.pk"})
    database.set_user_google_sub(uid, "sub-123")
    assert admin.patch(f"/api/users/{uid}", json={"email": "mover2@ul.edu.pk"}).status_code == 200
    u = database.get_user_by_id(uid)
    assert u["email"] == "mover2@ul.edu.pk" and u["google_sub"] is None
    assert admin.patch(f"/api/users/{uid}", json={"email": "admin-dup"}).status_code == 400
    # an e-mail already used by somebody else is refused
    assert invite(admin, "other.person@ul.edu.pk", "Other").status_code == 200
    assert admin.patch(f"/api/users/{uid}", json={"email": "other.person@ul.edu.pk"}).status_code == 400


def test_existing_password_user_creation_still_works(admin):
    r = admin.post("/api/users", json={"username": "legacy.guard", "password": "Legacy#Pass1", "role": "Guard"})
    assert r.status_code == 200
    c = make_client()
    assert c.post("/api/auth/login", json={"username": "legacy.guard", "password": "Legacy#Pass1"}).json()["must_change_password"] is True


def test_providers_endpoint_reveals_no_secret(monkeypatch):
    import config
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "id.apps.googleusercontent.com")
    monkeypatch.setattr(config, "GOOGLE_CLIENT_SECRET", "SECRET-VALUE")
    r = make_client().get("/api/auth/providers")
    assert r.json()["google"] is True and "SECRET" not in r.text and "googleusercontent" not in r.text
