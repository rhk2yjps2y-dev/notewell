# HIPAA guide

QuillBird implements the **technical safeguards** of the HIPAA Security Rule
([45 CFR 164.312](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C/section-164.312)).
This page maps each requirement to what QuillBird does and lists what you, the covered entity or
business associate, still have to do.

> **No software is "HIPAA certified", and nothing is unhackable.** HIPAA compliance is a property of
> your whole practice: how you deploy QuillBird, who can reach it, your risk analysis, your policies,
> your training and your agreements with vendors. QuillBird gives you the technical controls; you
> remain responsible for the rest. This page is not legal advice.

## What QuillBird does

### 164.312(a): Access control

| Requirement | How QuillBird meets it |
|---|---|
| Unique user identification (required) | Every person has their own account. There are no shared logins and no anonymous access: every API route except `/api/health` and the sign-in endpoints requires a session. |
| Emergency access procedure (required) | Administrators can reset any user's password or two-factor authentication. Keep an emergency administrator account in a sealed envelope or password vault (see below). |
| Automatic logoff (addressable) | Sessions end after **15 minutes** of inactivity (`QUILLBIRD_SESSION_IDLE_MINUTES`) and after **12 hours** regardless (`QUILLBIRD_SESSION_MAX_HOURS`). The browser clears the screen when this happens. A running recording keeps the session alive so a long visit isn't lost. |
| Encryption and decryption (addressable) | Transcripts, notes, visit labels and two-factor secrets are encrypted with **AES-256-GCM** before they are written to disk. Each value is bound to its record, so encrypted text can't be copied from one visit to another. |

Each user sees only their own visits. Administrators manage accounts but **cannot read other
clinicians' notes** through the app.

### 164.312(b): Audit controls

Every security-relevant event is written to an audit log:

- sign-ins (successful, failed and blocked), sign-outs, lockouts and password changes;
- two-factor changes and all user administration;
- every time a visit is listed, opened, created, edited, transcribed, regenerated or deleted;
- retention purges, and audit log exports and verifications.

Each entry records the time, user, action, record ID, outcome and IP address. **Entries never contain
patient information**: only opaque visit IDs. Administrators can browse, verify and export the log
(CSV) from **Settings → Audit log**.

### 164.312(c): Integrity

- The audit log is **append-only**: the database refuses to update or delete entries.
- Each entry carries an HMAC-SHA256 of the previous entry's hash and its own contents (a hash chain).
  **Verify integrity** recomputes the chain and pinpoints the first entry that was altered,
  inserted or removed, even by someone with direct access to the database file.
- AES-GCM authenticates every encrypted field, so tampered ciphertext is rejected instead of silently
  returning wrong text.

### 164.312(d): Person or entity authentication

- Passwords must be at least 12 characters, can't contain the username, and are checked against a
  list of common passwords. They are stored only as **scrypt** hashes.
- **Two-factor authentication** (TOTP, RFC 6238) works with any authenticator app. Set
  `QUILLBIRD_REQUIRE_2FA=true` to require it for everyone. Codes can't be reused.
- After **5 failed attempts** an account locks for 15 minutes (`QUILLBIRD_MAX_FAILED_LOGINS`,
  `QUILLBIRD_LOCKOUT_MINUTES`), and each IP address is rate-limited.
- New users get a temporary password and must choose their own at first sign-in.
- Session tokens are random 256-bit values, kept in an `HttpOnly`, `SameSite=Strict` cookie (`Secure`
  over HTTPS). The server stores only a SHA-256 hash of each token. Changing a password signs out every
  other device.
- The Chrome extension signs in with the same kind of session token, returned to it instead of set
  as a cookie and sent in an `Authorization: Bearer` header. It keeps the token in Chrome's
  memory-only session storage (never on disk, not readable by web pages), and the same inactivity
  and maximum-age limits apply. Requests from an extension origin are accepted only without a
  session cookie, so a signed-in browser session can't be used from another origin.

### 164.312(e): Transmission security

- QuillBird can serve HTTPS directly (`QUILLBIRD_TLS_CERTFILE`, `QUILLBIRD_TLS_KEYFILE`), or sit
  behind a TLS proxy. `docker compose --profile https up -d` starts one with
  [Caddy](https://caddyserver.com), which gets and renews certificates automatically.
- Over HTTPS, responses carry `Strict-Transport-Security`.
- A strict Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy:
  no-referrer` and `Cache-Control: no-store` on all data responses. Cross-site requests that change
  data are refused.
- The UI loads no third-party scripts, fonts or images.

### Data minimization

- **Audio is never stored.** It is transcribed and discarded.
- Visits are deleted automatically after 30 days (`QUILLBIRD_RETENTION_DAYS`). Deleted data is
  overwritten in the database file (`secure_delete`).
- No telemetry or analytics. API documentation endpoints are off by default.

## What you must do

1. **Run a risk analysis** (164.308(a)(1)) covering the server, the network and the devices clinicians
   use, and repeat it when things change.
2. **Use HTTPS** whenever anyone other than you, on the same machine, can reach QuillBird. Keep it bound
   to `127.0.0.1` (the default) or put it behind the Caddy profile or your own proxy.
3. **Sign a BAA** with every vendor that touches PHI: your hosting provider and any cloud AI provider
   you enable (for example, Anthropic for Claude). To avoid sending PHI to any third party, use
   `whisper-local` and `ollama`.
4. **Protect the encryption key.** By default it is created at `data/secret.key` (readable only by the
   QuillBird user). For stronger protection, store it in a secrets manager and pass it as
   `QUILLBIRD_ENCRYPTION_KEY`, so a stolen disk or backup alone can't be decrypted. **If you lose the
   key, the notes cannot be recovered.**
5. **Back up** the data directory and the key **separately**, encrypt the backups, and test restoring
   them (164.308(a)(7)).
6. **Turn on full-disk encryption** on the server and on clinicians' devices, and keep the OS and
   QuillBird up to date.
7. **Turn on two-factor authentication** (`QUILLBIRD_REQUIRE_2FA=true` is recommended).
8. **Manage accounts:** disable users the day they leave, review the user list regularly, and keep at
   least two administrators so you are never locked out.
9. **Review the audit log** regularly, run **Verify integrity**, and keep exports for your retention
   period (HIPAA documentation is typically kept for six years).
10. **Write policies and train staff** on patient consent for recording, reviewing AI drafts before
    they enter the record, and reporting incidents.

## Reporting a security issue

See [SECURITY.md](../SECURITY.md). Please report vulnerabilities privately.
