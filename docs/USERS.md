# CTC User Management

## API endpoints

Public:

- POST /api/auth/register
- GET /api/users/{id}/image

Signed-in user:

- GET /api/users/me
- PATCH /api/users/me
- PUT /api/users/me/image
- DELETE /api/users/me/image
- GET /api/users/me/author-requests
- POST /api/users/me/author-requests

Administrator:

- GET /api/admin/users
- DELETE /api/admin/users/{id}
- GET /api/admin/author-requests?status=pending|approved|rejected
- PATCH /api/admin/author-requests/{id}
- WebSocket /api/admin/author-requests/live

Errors use the shared format `{"error":{"code":"...","message":"..."}}`.
Responses with personal data are sent with `Cache-Control: no-store`.

## Registration

Registration always creates an angler account. The role is never read
from the request body.

Email addresses are trimmed and stored in lower case. A duplicate
email returns 409. Passwords are hashed with the shared Werkzeug scrypt
utilities and must contain at least 8 characters.

Request bodies are limited to 16 KiB.

## Profile

PATCH /api/users/me updates the personal data. A password change
requires the current password.

Profile images are stored in PostgreSQL (migration 003). PNG, JPEG and
WebP images up to 1 MiB are accepted; the type is checked from the file
content, not only from the Content-Type header. The image URL contains
a version key, so a new image is shown immediately while unchanged
images can be cached for 300 seconds.

## Administration

The first administrator is created with a command line operation:

    docker compose exec engine flask --app "ctc_engine:create_app()" promote-admin admin@example.com

The administrator role is checked from the database on every request,
so a changed role takes effect without a new login.

Administrator accounts cannot be deleted through the API (409).
Deleting a user also removes the user's profile image and author
requests, and the authentication middleware rejects the user's
remaining tokens.

## Author role requests

An angler can have only one pending request. The rule is enforced by a
partial unique index (migration 004), so concurrent requests produce
exactly one 201 and 409 for the rest.

An administrator approves or rejects a pending request. A rejection
requires a reason of up to 1000 characters. The decision and the role
change are stored in the same transaction, with the user row locked
before the request row; concurrent decisions produce one 200 and 409
for the rest. After a rejection the user may send a new request.

## Email notifications

The user receives an email when the request is approved or rejected.
A rejection email contains the reason.

Emails are sent from a separate process, so the HTTP response does not
wait for the SMTP server. A delivery failure is logged without the SMTP
password and does not change the saved decision.

SMTP is optional. Without CTC_SMTP_HOST the email is only written to
the Engine log. The password is read from the smtp_password Docker
secret (CTC_SMTP_PASSWORD_FILE) and never from environment variables.
Credentials require STARTTLS or SSL.

## Real-time administrator view

The administrator page uses a WebSocket (Flask-Sock) at
/api/admin/author-requests/live, through the same Nginx gateway.

The access token is sent as the first message, never in the URL:

    {"type": "auth", "token": "<access token>"}

The server sends the pending requests whenever they change:

    {"type": "author_requests", "requests": [...]}

Every check uses the shared AuthenticationService, so token expiry,
logout and role changes close the connection. Close codes:

| Code | Meaning | Client behaviour |
| --- | --- | --- |
| 4401 | Missing, invalid, expired or revoked token | Clears the session, shows login |
| 4403 | Not an administrator or foreign Origin | Stops |
| 1013 | Too many live connections in the worker | Reconnects |
| 1011 | Internal error | Reconnects |

The client reconnects after 1, 2, 5 and then every 10 seconds.

The server reads PostgreSQL every 2 seconds and sends a ping every
25 seconds, below the 60 second Nginx read timeout. Redis is not used
for the feed. Gunicorn runs gthread workers (2 workers, 8 threads); each
worker accepts at most 4 live connections, so threads remain free for
REST requests.

## Frontend

Routes: /register, /profile, /admin/users, /admin/author-requests.

Administrator pages are reached from the profile page. The author
request panel is shown on the profile of an angler.

## Testing

Backend: pytest with branch coverage, including concurrency tests for
requests and decisions, SMTP delivery against a local test server, and
WebSocket authentication and connection limits.

Frontend: Vitest, and Playwright in client/e2e/users.spec.ts with a
mocked WebSocket.

Docker integration: engine/tests/author_requests_integration_smoke.py
runs through the Nginx gateway. It checks authentication and Origin
rules, several simultaneous connections, reconnecting, the connection
limit, REST availability while connections are open, concurrent
requests and decisions, and logout. It creates and removes its own
temporary accounts.
