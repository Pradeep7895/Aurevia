# AUREVIA — Exclusive Super Admin Security & Setup Guide

This document describes AUREVIA's exclusive Super Admin security architecture, backend configuration, provisioning, 2FA/passkey hardening, audit logging, and controlled recovery procedures.

---

## 1. Architecture Overview

AUREVIA enforces a **single, exclusive Super Admin** (`Role.ADMIN` with `users.is_super_admin = TRUE`), bound to your personal Google account:

- **Google Sign-In / OIDC Reuse:** Extends the existing Authorization Code + PKCE (`S256`) flow in `backend/app/services/google_oauth.py` (`openid email profile`), with `RS256` JWKS signature, `iss`, `aud`, `exp`, `iat`, `nonce`, single-use Redis `state`, and `HttpOnly` cookie binding (`hms_oauth_state`).
- **Database Enforcement (`users`):**
  - `users.is_super_admin` (`BOOLEAN NOT NULL DEFAULT FALSE`) with PostgreSQL partial unique index `uq_users_single_super_admin` (`WHERE is_super_admin IS TRUE`), preventing more than one Super Admin row at the database level.
  - `users.google_sub` (`VARCHAR(64) UNIQUE`) stores Google's immutable subject identifier (`sub`), preventing duplicate Google accounts.
  - `refresh_tokens.auth_at` carries the original interactive authentication timestamp across refresh rotations so step-up reauthentication windows cannot be silently extended.
- **No Auto-Promotion by Email:** A user signing in with Google is **never** automatically granted Super Admin privileges simply because their email matches `AUREVIA_SUPER_ADMIN_EMAIL`. Only the record explicitly provisioned by the trusted backend CLI (`is_super_admin = TRUE`) can bind its verified `google_sub` on first sign-in.
- **No Public or Secondary Admin Creation:** `POST /api/v1/admin/users` rejects creating additional admins (`403 SUPER_ADMIN_EXCLUSIVE`), and `AdminUser` (`require_role(Role.ADMIN)`) enforces `is_authorized_super_admin(user)` on every admin request.
- **Step-Up Reauthentication (`RecentSuperAdmin`):** High-sensitivity mutations (`PATCH /api/v1/admin/users/{id}`, `PUT /api/v1/admin/settings`, `POST /api/v1/admin/bookings/{code}/refund`) require an interactive Google authentication (`auth_at`) within `SUPER_ADMIN_REAUTH_MINUTES` (default `15` minutes).

---

## 2. Environment Variables (Backend Only)

Configure these strictly in your backend environment / `.env` or secret manager (never commit `.env` or expose these values to `frontend/`):

| Variable | Purpose | Example |
|---|---|---|
| `GOOGLE_CLIENT_ID` | Google OAuth Web client ID | `123456-abc.apps.googleusercontent.com` |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret | *(secret manager / `.env`)* |
| `GOOGLE_REDIRECT_URI` | Exact callback URL registered in Google Cloud | `https://your-domain/auth/google/callback` |
| `AUREVIA_SUPER_ADMIN_EMAIL` | Your personal Google email authorized as sole Super Admin | `your-personal-email@gmail.com` |
| `AUREVIA_SUPER_ADMIN_GOOGLE_SUB` | Optional permanent Google `sub` lock once bound on first login | *(copied after first Google login)* |
| `SUPER_ADMIN_REAUTH_MINUTES` | Fresh interactive Google auth window for sensitive admin actions | `15` |

> Maintain separate Google OAuth credentials, `JWT_SECRET`, and database environments between `development`, `staging`, and `production`. In `staging`/`production`, AUREVIA enforces a >=32-character non-placeholder `JWT_SECRET`.

---

## 3. Initial Provisioning & Permanent `sub` Pinning

Never hardcode your email in code. Follow this sequence on the backend host:

1. **Set `AUREVIA_SUPER_ADMIN_EMAIL`** in your private `.env` (or production secret manager).
2. **Apply database migrations:**
   ```bash
   cd backend
   uv run alembic upgrade head
   ```
3. **Run trusted backend provisioning:**
   ```bash
   # Use --demote-other-admins if any seeded/legacy Role.ADMIN (e.g. admin@example.com) exists
   uv run python -m app.cli.super_admin provision --demote-other-admins
   ```
   - Inside Docker Compose:
     ```bash
     docker compose exec api uv run python -m app.cli.super_admin provision --demote-other-admins
     ```
4. **First Google Sign-In (`sub` binding):**
   - Click **Continue with Google** on AUREVIA's sign-in page with your authorized Google account.
   - AUREVIA validates the Google ID token, verifies `is_super_admin = TRUE` and `email`, permanently binds your `google_sub`, and logs `super_admin.google_sub_bound` + `auth.super_admin_login_success`.
5. **(Recommended) Pin `AUREVIA_SUPER_ADMIN_GOOGLE_SUB` in `.env`:**
   ```bash
   uv run python -m app.cli.super_admin status
   ```
   Copy the bound `google_sub` value into `AUREVIA_SUPER_ADMIN_GOOGLE_SUB=` in `.env` and restart the backend for defense-in-depth.

---

## 4. Personal Google Account Security & 2FA Recommendations

Because AUREVIA delegates primary identity verification for Super Admin access to Google OAuth / OpenID Connect, your personal Google Account security directly protects platform administration:

1. **Enable Google 2-Step Verification (2SV):** Turn on 2-Step Verification at [myaccount.google.com/security](https://myaccount.google.com/security).
2. **Use Phishing-Resistant Factors:** Prefer **Passkeys / Hardware Security Keys** (FIDO2/WebAuthn) or an **Authenticator App**; disable SMS fallback where possible to eliminate SIM-swap risk.
3. **Skip Duplicate Local Passwords / 2FA:** AUREVIA blocks password-based login for the configured Super Admin whenever Google Sign-In is enabled (`GOOGLE_AUTH_REQUIRED`), relying on Google's verified authentication rather than a weaker secondary password.
4. **Monitor Active Sessions & Connected Apps:** Periodically audit *Your devices*, *Third-party apps & services*, and recent security activity in Google Account settings, and sign out unrecognized devices.
5. **Account Compromise Response:** Revoke the session in Google Account Security and immediately run `recover` or revoke tokens in AUREVIA (`refresh_tokens`).

---

## 5. Controlled Recovery Procedure

AUREVIA intentionally provides **no** public HTTP recovery or admin-claim endpoint. Never attempt recovery solely by changing an email column.

### Scenario 1: You recover your existing Google account (same `sub`)
1. Complete Google's official recovery flow using your Google recovery email, recovery phone, or backup passkey/hardware key.
2. Sign in normally via **Continue with Google** on AUREVIA.

### Scenario 2: Permanent loss of your Google account (rotating to a new verified Google account)
Requires direct server/infrastructure operator access to both backend CLI and `.env`:

1. Update `AUREVIA_SUPER_ADMIN_EMAIL` (and clear or update `AUREVIA_SUPER_ADMIN_GOOGLE_SUB`) in `.env` / secrets manager to your verified replacement Google account.
2. Run the controlled recovery CLI on the backend:
   ```bash
   uv run python -m app.cli.super_admin recover \
     --new-email your-new-verified@gmail.com \
     --reason "Lost primary Google account; verified operator recovery" \
     --confirm
   ```
   This atomically:
   - Revokes all active refresh tokens on the old Super Admin identity.
   - Demotes any previous admin account (or clears the compromised `google_sub` if rotating the same user record).
   - Grants `is_super_admin = TRUE` solely to the replacement account and writes `super_admin.recovered` to `audit_logs`.
3. Restart `api` / `worker`, sign in via **Continue with Google** with the replacement account to bind its new `google_sub`, and pin `AUREVIA_SUPER_ADMIN_GOOGLE_SUB`.

---

## 6. Audit Logging & Alerting

`audit_logs` records all security-relevant actions with `actor_user_id`, `action`, `entity`, `entity_id`, `before`, `after`, `outcome` (`success` / `denied`), `request_id` (`X-Request-ID`), `ip`, and `created_at`:

- **Events Recorded:**
  - `super_admin.provisioned`, `super_admin.other_admins_demoted`, `super_admin.google_sub_bound`, `super_admin.recovered`
  - `auth.super_admin_login_success`, `auth.super_admin_login_denied`, `auth.login_failed`, `auth.login_rate_limited`, `auth.google_failed`, `auth.google_link_failed`
  - `security.reauth_required`, `user.update`, `user.create_admin_denied`
  - `hotel.register`, `hotel.approve`, `hotel.reject`, `hotel.suspend`, `hotel.admin_update`, `hotel.update_profile`, `hotel.payment_settings`
  - `booking.admin_cancel`, `booking.refund`, `booking.cancel_request_decision`
  - `settings.update`, `coupon.create`, `coupon.update`, `review.*`, `amenity.create`, `policy.create`, `landmark.create`
- **Tamper Protection:**
  - PostgreSQL trigger `trg_audit_logs_immutable` (`BEFORE UPDATE OR DELETE ON audit_logs`) blocks row modifications and deletions at the database layer.
  - Sensitive keys (`password`, `access_token`, `refresh_token`, `id_token`, `client_secret`, `code`, `code_verifier`, `link_token`) are stripped/redacted by `sanitize_audit_data` before persistence.
  - `audit_isolated` commits failed authentication/authorization events in an independent session so HTTP `401`/`403` rollbacks never erase audit trails.
- **Suspicious Activity Alerts:** Blocked Super Admin login/escalation attempts create an in-app `security_alert` notification and email the Super Admin via `notify_suspicious_super_admin_attempt`.

---

## 7. Remaining Operational Security Considerations

1. **HTTPS & Cookies:** Run `APP_ENV=production` behind TLS (`https://`) so `Secure` cookies and `Strict-Transport-Security` headers are enforced (`GOOGLE_REDIRECT_URI` must use `https://` in production).
2. **Reverse Proxy Trust:** Set `TRUSTED_PROXIES` accurately to your reverse proxy CIDR so rate limits and `audit_logs.ip` resolve real client IPs without allowing `X-Forwarded-For` spoofing.
3. **Database Least Privilege & Offsite Audit Backups:** Restrict direct `psql` / superuser DB access in production; back up `audit_logs` to append-only object storage or centralized SIEM logs for forensic retention.
4. **Google Cloud Console Hygiene:** Keep the OAuth Consent Screen limited to `openid`, `email`, `profile`, and restrict authorized redirect URIs strictly to exact callback paths.
