# Phase 2 explained (interview notes)

## How sign-in works

```text
AuthPage -> useLogin -> services/api.ts -> POST /api/auth/login
  -> rate limit check -> look up user -> verify Argon2 hash
  -> create random token, store only its SHA-256 hash in user_sessions
  -> send token back in an HttpOnly cookie
Every later request: cookie -> CurrentUser dependency -> hash -> find unexpired session
```

## Files

| Path (under `backend/`) | Job |
|---|---|
| `app/models/` | The tables: `users`, `user_sessions`, `audit_logs` |
| `migrations/` | Versioned changes to the database structure (Alembic) |
| `app/schemas/auth.py` | What requests and responses may contain |
| `app/security/` | Password hashing, tokens, rate limiting, `CurrentUser` |
| `app/services/auth.py` | Account and session logic |
| `app/api/auth.py` | HTTP endpoints |

## Questions you may be asked

**Why server sessions instead of JWT?**
Sign-out must really end access. A session is a database row, so deleting it works at once.
A JWT stays valid until it expires unless you also keep a block list. The cost is one
database lookup per request, which is fine at this size.

**Why are passwords and tokens hashed differently?**
People choose guessable passwords, so they get Argon2id, which is deliberately slow.
A token is 32 random bytes that cannot be guessed, so a fast SHA-256 is enough.

**Why an HttpOnly cookie and not `localStorage`?**
Injected JavaScript can read `localStorage`. It cannot read an HttpOnly cookie.

**Cookies are sent automatically. What stops another site using them (CSRF)?**
`SameSite=Lax` on the cookie, plus the server refuses writes whose `Origin` is not ours.

**How is one user's data kept from another?**
Queries filter by the owner (`find_session` in `services/auth.py`). Someone else's ID returns
404, so it does not even confirm the record exists. Datasets will follow the same pattern.

**How do you stop password guessing?**
Five failed attempts per address and email, and 30 attempts per address, in five minutes. Unknown emails and
wrong passwords give the same message and take similar time.

## Known limits

- Rate limit counters are in memory: they reset on restart and are per server process.
- Registration says when an email is taken, which reveals that the account exists.
- No password reset or email verification yet.
- Set `COOKIE_SECURE=true` when the site is served over HTTPS.
