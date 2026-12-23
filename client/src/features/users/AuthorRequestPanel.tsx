import { useEffect, useState } from 'react';

import { createAuthorRequest, getMyAuthorRequest } from './author-requests-api';
import type { AuthorRequest } from './author-requests-api';

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString('sr-RS');
}

function createErrorMessage(status: number): string {
  switch (status) {
    case 409:
      return 'Zahtev već čeka odluku ili već imaš ulogu autora.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Slanje zahteva nije uspelo. Pokušaj ponovo.';
  }
}

export function AuthorRequestPanel() {
  const [request, setRequest] = useState<AuthorRequest | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    void getMyAuthorRequest().then((result) => {
      if (!active) {
        return;
      }

      if (result.ok) {
        setRequest(result.data);
      } else {
        setError('Status zahteva trenutno nije moguće učitati.');
      }

      setLoaded(true);
    });

    return () => {
      active = false;
    };
  }, []);

  async function submitRequest(): Promise<void> {
    setPending(true);
    setError(null);

    try {
      const result = await createAuthorRequest();

      if (result.ok) {
        setRequest(result.data);
      } else {
        setError(createErrorMessage(result.status));
      }
    } catch {
      setError('Slanje zahteva nije uspelo. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  const canApply = loaded && request?.status !== 'pending';

  return (
    <section className="author-request-panel" aria-labelledby="author-request-title">
      <h2 id="author-request-title" className="profile-section-title">
        Uloga autora
      </h2>

      <p className="auth-subtitle">
        Autori mogu da objavljuju nove ribolovne lokacije. Zahtev odobrava administrator.
      </p>

      {!loaded && <p role="status">Učitavanje...</p>}

      {request?.status === 'pending' && (
        <p className="auth-success" role="status">
          Zahtev je poslat {formatDate(request.createdAt)} i čeka odluku administratora.
        </p>
      )}

      {request?.status === 'rejected' && (
        <p className="auth-error">Prethodni zahtev je odbijen. Razlog: {request.rejectionReason}</p>
      )}

      {error !== null && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}

      {canApply && (
        <button
          className="primary-button"
          type="button"
          disabled={pending}
          onClick={() => {
            void submitRequest();
          }}
        >
          {pending ? 'Slanje...' : 'Zatraži ulogu autora'}
        </button>
      )}
    </section>
  );
}
