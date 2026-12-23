import { useEffect, useState } from 'react';
import { Navigate } from 'react-router';

import { useAuthSession } from '../auth/use-auth-session';

import { MAX_REJECTION_REASON_LENGTH, decideAuthorRequest } from './author-requests-api';
import type { AuthorDecision, AuthorRequest } from './author-requests-api';
import { connectAuthorRequestFeed } from './author-requests-feed';
import type { FeedStatus } from './author-requests-feed';

const STATUS_LABELS: Record<FeedStatus, string> = {
  connecting: 'Povezivanje...',
  live: 'Uživo',
  reconnecting: 'Veza je prekinuta, ponovno povezivanje...',
  unauthorized: 'Sesija je istekla. Prijavi se ponovo.',
  forbidden: 'Ova stranica je dostupna samo administratoru.',
};

function decisionErrorMessage(status: number): string {
  switch (status) {
    case 409:
      return 'Zahtev je već obrađen.';

    case 404:
      return 'Zahtev više ne postoji.';

    case 400:
      return 'Unesi razlog odbijanja.';

    case 403:
      return 'Nemaš dozvolu za ovu akciju.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Čuvanje odluke nije uspelo. Pokušaj ponovo.';
  }
}

export function AdminAuthorRequestsPage() {
  const session = useAuthSession();

  const [requests, setRequests] = useState<AuthorRequest[] | null>(null);
  const [status, setStatus] = useState<FeedStatus>('connecting');
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const signedIn = session !== null;

  useEffect(() => {
    if (!signedIn) {
      return;
    }

    return connectAuthorRequestFeed({ onRequests: setRequests, onStatus: setStatus });
  }, [signedIn]);

  async function decide(request: AuthorRequest, decision: AuthorDecision): Promise<void> {
    const trimmed = reason.trim();

    if (decision === 'reject' && (trimmed === '' || trimmed.length > MAX_REJECTION_REASON_LENGTH)) {
      setError('Unesi razlog odbijanja (najviše 1000 karaktera).');
      setMessage(null);
      return;
    }

    setPending(true);
    setError(null);
    setMessage(null);

    try {
      const result = await decideAuthorRequest(request.id, decision, trimmed);
      const fullName = `${request.user.firstName} ${request.user.lastName}`;

      if (result.ok || result.status === 404 || result.status === 409) {
        setRequests((current) => current?.filter((item) => item.id !== request.id) ?? null);
        setRejectingId(null);
        setReason('');
      }

      if (result.ok) {
        setMessage(
          decision === 'approve'
            ? `Zahtev korisnika ${fullName} je odobren.`
            : `Zahtev korisnika ${fullName} je odbijen.`,
        );
      } else {
        setError(decisionErrorMessage(result.status));
      }
    } catch {
      setError('Čuvanje odluke nije uspelo. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  if (!signedIn) {
    return <Navigate to="/login" replace />;
  }

  const blocked = status === 'unauthorized' || status === 'forbidden';

  return (
    <section className="auth-card admin-card" aria-labelledby="author-requests-title">
      <h1 id="author-requests-title">Zahtevi za ulogu autora</h1>

      <p
        className={`feed-status feed-status-${status}`}
        role={blocked ? 'alert' : 'status'}
        aria-live="polite"
      >
        {STATUS_LABELS[status]}
      </p>

      {error !== null && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}

      {message !== null && (
        <p className="auth-success" role="status">
          {message}
        </p>
      )}

      {!blocked && requests?.length === 0 && (
        <p className="auth-subtitle">Nema zahteva koji čekaju odluku.</p>
      )}

      {!blocked && requests !== null && requests.length > 0 && (
        <ul className="request-list" aria-label="Zahtevi na čekanju">
          {requests.map((request) => {
            const fullName = `${request.user.firstName} ${request.user.lastName}`;

            return (
              <li key={request.id} className="request-card" aria-label={fullName}>
                <div>
                  <span className="admin-user-name">{fullName}</span>
                  <span className="admin-user-email">{request.user.email}</span>
                  <span className="admin-user-email">
                    Poslato {new Date(request.createdAt).toLocaleString('sr-RS')}
                  </span>
                </div>

                {rejectingId === request.id ? (
                  <form
                    className="auth-form request-reject-form"
                    noValidate
                    onSubmit={(event) => {
                      event.preventDefault();

                      if (!pending) {
                        void decide(request, 'reject');
                      }
                    }}
                  >
                    <label htmlFor={`reason-${request.id}`}>Razlog odbijanja</label>
                    <textarea
                      id={`reason-${request.id}`}
                      value={reason}
                      maxLength={MAX_REJECTION_REASON_LENGTH}
                      rows={3}
                      disabled={pending}
                      onChange={(event) => {
                        setReason(event.target.value);
                      }}
                    />

                    <div className="admin-actions">
                      <button className="danger-button" type="submit" disabled={pending}>
                        Potvrdi odbijanje
                      </button>
                      <button
                        className="secondary-button"
                        type="button"
                        disabled={pending}
                        onClick={() => {
                          setRejectingId(null);
                          setReason('');
                        }}
                      >
                        Otkaži
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="admin-actions">
                    <button
                      className="primary-button"
                      type="button"
                      disabled={pending}
                      aria-label={`Odobri zahtev korisnika ${fullName}`}
                      onClick={() => {
                        void decide(request, 'approve');
                      }}
                    >
                      Odobri
                    </button>
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={pending}
                      aria-label={`Odbij zahtev korisnika ${fullName}`}
                      onClick={() => {
                        setRejectingId(request.id);
                        setReason('');
                        setError(null);
                        setMessage(null);
                      }}
                    >
                      Odbij
                    </button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
