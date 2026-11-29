# Google sign-in ("Continue with Google")

NPRS uses the standard OpenID Connect authorization-code flow. The secret stays on the server; the browser only ever sees Google's public pages.

## What it does (and refuses)
- Only people an administrator **invited and who activated** their account can use it, and **only with the e-mail address that was invited**.
- A Google address nobody invited is refused: no account is created, and the refusal is written to the audit history.
- Google never sets or changes a role. Roles live only in the NPRS database and are changed only by an administrator.
- The first successful Google sign-in links that Google account (its permanent id, `sub`) to the user. Later sign-ins must match it, so a recycled e-mail address cannot take over an account. One Google account can be linked to one user only. If an administrator changes a user's e-mail, the link is removed.
- A person who is still *Invited* (has not set a password) must use the invitation link first.
- The state, nonce and PKCE values are random and single-use (10 minutes); the ID token's issuer, audience, expiry, nonce and "e-mail verified" are checked on the server.

## One-time setup (about 10 minutes, free)
1. Open <https://console.cloud.google.com/> and create or choose a project (e.g. "UL NPRS").
2. **APIs & Services → OAuth consent screen**: choose *Internal* if the university uses Google Workspace (only `@ul.edu.pk`-style accounts can then sign in), otherwise *External*. Fill the app name ("UL NPRS"), support e-mail, and save. (Scopes `openid`, `email`, `profile` need no review.)
3. **APIs & Services → Credentials → Create credentials → OAuth client ID → Web application.**
4. **Authorized redirect URI** (exact match, including `http`/`https` and the port):
   - on the gate computer: `http://localhost:8000/api/auth/google/callback`
   - on a server with a domain: `https://gate.ul.edu.pk/api/auth/google/callback`
5. Copy the **Client ID** and **Client secret** into `ugv.env` (never into any frontend file, never into git):
   ```
   UGV_PUBLIC_URL=http://localhost:8000          # or https://gate.ul.edu.pk
   GOOGLE_CLIENT_ID=1234567890-abcdef.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-...
   ```
6. Restart NPRS. The sign-in page now shows **Continue with Google**; without these values the button is not shown at all.

Notes: Google accepts plain `http` only for `localhost`. Any other address must use HTTPS (put NPRS behind a reverse proxy such as Caddy or nginx). If the consent screen is *External* and in "Testing" mode, add the invited e-mails as test users.

## Test it
Invite yourself (Users → Invite user), activate the account with the e-mailed link, sign out, press **Continue with Google** and choose the same address. Try a different Google account: it must be refused with "has not been invited".

## Troubleshooting
| Message on the sign-in page | Meaning |
|---|---|
| Google sign-in is not set up | `GOOGLE_CLIENT_ID/SECRET` missing in `ugv.env` |
| redirect_uri_mismatch (Google page) | the URI in step 4 differs from `UGV_PUBLIC_URL` + `/api/auth/google/callback` |
| has not been invited | that e-mail is not a user: invite it first |
| activate first | the invitation was never activated |
| does not match the one linked | different Google account than the one linked; an administrator can change the user's e-mail to reset the link |

## Invitation e-mails
Fill **Settings → Daily e-mail report** (SMTP host, port, user, app password) or the `UGV_SMTP_*` values in `ugv.env`. Gmail needs an *App password*. Without SMTP the invitation is still created and the administrator is shown the single-use link to hand over personally.
