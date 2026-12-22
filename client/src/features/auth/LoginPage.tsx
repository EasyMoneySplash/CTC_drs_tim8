import { useState } from 'react';
import { Navigate } from 'react-router';

import { login } from './auth-api';
import { useAuthSession } from './use-auth-session';

function loginErrorMessage(status: number): string {
  switch (status) {
    case 401:
      return 'Email ili lozinka nisu ispravni.';

    case 429:
      return 'Prijava je privremeno blokirana. Pokušaj kasnije.';

    case 400:
    case 413:
      return 'Proveri unete podatke.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Prijava nije uspela. Pokušaj ponovo.';
  }
}

export function LoginPage() {
  const session = useAuthSession();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitLogin(): Promise<void> {
    setPending(true);
    setError(null);

    try {
      const result = await login(email, password);

      if (!result.ok) {
        setError(loginErrorMessage(result.status));
        setPassword('');
      }
    } catch {
      setError('Prijava nije uspela. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  if (session !== null) {
    return <Navigate to="/" replace />;
  }

  return (
    <section className="auth-card" aria-labelledby="login-title">
      <h1 id="login-title">Prijava</h1>
      <p className="auth-subtitle">Catch Trade Connect</p>

      <form
        className="auth-form"
        onSubmit={(event) => {
          event.preventDefault();

          if (!pending) {
            void submitLogin();
          }
        }}
      >
        <label htmlFor="login-email">Email adresa</label>

        <input
          id="login-email"
          type="email"
          autoComplete="username"
          placeholder="korisnik@example.com"
          value={email}
          onChange={(event) => {
            setEmail(event.target.value);
          }}
          maxLength={254}
          disabled={pending}
          required
        />

        <label htmlFor="login-password">Lozinka</label>

        <input
          id="login-password"
          type="password"
          autoComplete="current-password"
          placeholder="Unesite lozinku"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
          maxLength={1024}
          disabled={pending}
          required
        />

        {error !== null && (
          <p className="auth-error" role="alert">
            {error}
          </p>
        )}

        <button className="primary-button" type="submit" disabled={pending}>
          {pending ? 'Prijavljivanje...' : 'Prijavi se'}
        </button>
      </form>
    </section>
  );
}
