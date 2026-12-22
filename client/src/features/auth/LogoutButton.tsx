import { useState } from 'react';
import { useNavigate } from 'react-router';

import { logout } from './auth-api';

export function LogoutButton() {
  const navigate = useNavigate();

  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitLogout(): Promise<void> {
    setPending(true);
    setError(null);

    try {
      const result = await logout();

      if (result.ok) {
        void navigate('/login', { replace: true });
      } else {
        setError('Odjava nije uspela. Pokušaj ponovo.');
      }
    } catch {
      setError('Odjava nije uspela. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="logout-control">
      <button
        className="secondary-button"
        type="button"
        disabled={pending}
        onClick={() => {
          void submitLogout();
        }}
      >
        {pending ? 'Odjavljivanje...' : 'Odjava'}
      </button>

      {error !== null && (
        <p className="auth-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
