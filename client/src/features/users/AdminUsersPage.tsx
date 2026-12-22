import { useEffect, useState } from 'react';
import { Navigate } from 'react-router';

import { useAuthSession } from '../auth/use-auth-session';

import { ROLE_LABELS } from './user-roles';
import { deleteUser, listUsers } from './users-api';
import type { PublicUser } from './users-api';

function loadErrorMessage(status: number): string {
  return status === 403
    ? 'Ova stranica je dostupna samo administratoru.'
    : 'Korisnike trenutno nije moguće učitati.';
}

function deleteErrorMessage(status: number): string {
  switch (status) {
    case 404:
      return 'Korisnik više ne postoji.';

    case 409:
      return 'Ovaj nalog nije moguće obrisati.';

    case 403:
      return 'Nemaš dozvolu za ovu akciju.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Brisanje nije uspelo. Pokušaj ponovo.';
  }
}

export function AdminUsersPage() {
  const session = useAuthSession();

  const [users, setUsers] = useState<PublicUser[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const signedIn = session !== null;

  useEffect(() => {
    if (!signedIn) {
      return;
    }

    let active = true;

    void listUsers().then((result) => {
      if (!active) {
        return;
      }

      if (result.ok) {
        setUsers(result.data);
      } else {
        setLoadError(loadErrorMessage(result.status));
      }
    });

    return () => {
      active = false;
    };
  }, [signedIn]);

  function removeFromList(userId: string): void {
    setUsers((current) => current?.filter((user) => user.id !== userId) ?? null);
  }

  async function removeUser(user: PublicUser): Promise<void> {
    setPending(true);
    setError(null);
    setMessage(null);

    try {
      const result = await deleteUser(user.id);

      if (result.ok) {
        removeFromList(user.id);
        setMessage(`Nalog ${user.email} je obrisan.`);
      } else {
        if (result.status === 404) {
          removeFromList(user.id);
        }

        setError(deleteErrorMessage(result.status));
      }
    } catch {
      setError('Brisanje nije uspelo. Pokušaj ponovo.');
    } finally {
      setPending(false);
      setConfirmingId(null);
    }
  }

  if (!signedIn) {
    return <Navigate to="/login" replace />;
  }

  if (loadError !== null) {
    return (
      <section className="auth-card">
        <h1>Korisnici</h1>
        <p className="auth-error" role="alert">
          {loadError}
        </p>
      </section>
    );
  }

  if (users === null) {
    return (
      <section className="auth-card">
        <h1>Korisnici</h1>
        <p role="status">Učitavanje...</p>
      </section>
    );
  }

  return (
    <section className="auth-card admin-card" aria-labelledby="admin-users-title">
      <h1 id="admin-users-title">Korisnici</h1>
      <p className="auth-subtitle">Ukupno korisnika: {users.length}</p>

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

      <div className="admin-table-wrapper">
        <table className="admin-table">
          <thead>
            <tr>
              <th scope="col">Korisnik</th>
              <th scope="col">Uloga</th>
              <th scope="col">Država</th>
              <th scope="col">Član od</th>
              <th scope="col">Akcija</th>
            </tr>
          </thead>

          <tbody>
            {users.map((user) => {
              const fullName = `${user.firstName} ${user.lastName}`;

              return (
                <tr key={user.id}>
                  <td>
                    <span className="admin-user-name">{fullName}</span>
                    <span className="admin-user-email">{user.email}</span>
                  </td>
                  <td>{ROLE_LABELS[user.role]}</td>
                  <td>{user.country}</td>
                  <td>{new Date(user.createdAt).toLocaleDateString('sr-RS')}</td>
                  <td>
                    {user.role === 'admin' ? (
                      <span className="admin-user-email">—</span>
                    ) : confirmingId === user.id ? (
                      <div className="admin-actions">
                        <button
                          className="danger-button"
                          type="button"
                          disabled={pending}
                          aria-label={`Potvrdi brisanje korisnika ${fullName}`}
                          onClick={() => {
                            void removeUser(user);
                          }}
                        >
                          {pending ? 'Brisanje...' : 'Potvrdi'}
                        </button>
                        <button
                          className="secondary-button"
                          type="button"
                          disabled={pending}
                          onClick={() => {
                            setConfirmingId(null);
                          }}
                        >
                          Otkaži
                        </button>
                      </div>
                    ) : (
                      <button
                        className="secondary-button"
                        type="button"
                        disabled={pending}
                        aria-label={`Obriši korisnika ${fullName}`}
                        onClick={() => {
                          setConfirmingId(user.id);
                          setError(null);
                          setMessage(null);
                        }}
                      >
                        Obriši
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
