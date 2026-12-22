# CTC Authentication

## API endpoints

- POST /api/auth/login
- POST /api/auth/logout

Login accepts an email address and password and returns a
Bearer access token with a lifetime of 3600 seconds.

Protected endpoints require an Authorization header.

## Password security

Passwords are hashed using Werkzeug and scrypt.

Registration and login share the same password hashing utilities.

## Login lockout

Failed login attempts are tracked in Redis.

After three failed attempts, login is blocked for 900 seconds.
Before the threshold is reached, the counter expires after
900 seconds without another failed attempt.

Attempts during a lockout do not extend its duration.

Successful login clears the failed attempt counter.
Redis transactions prevent lost concurrent updates.

## Token revocation

Logout revokes the current JWT using its unique JTI claim.

The revocation record expires at the original token expiration time.

The authentication middleware also retrieves the current user role
from PostgreSQL and rejects tokens belonging to deleted users.

## Frontend

Access tokens are stored in application memory, not browser storage.

Refreshing the page requires a new login.

React Router provides the shared application navigation.

## Testing

Backend: pytest with branch coverage.

Frontend: Vitest and Playwright.

Docker integration: engine/tests/auth_integration_smoke.py.

The Docker test creates and removes its own temporary test account.
