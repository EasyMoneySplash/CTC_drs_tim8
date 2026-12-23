import { useState } from 'react';
import { Link, Navigate } from 'react-router';

import { useAuthSession } from '../auth/use-auth-session';

import { ProfileFields } from './ProfileFields';
import { register } from './users-api';
import { LIMITS, validateRegistration } from './user-validation';
import type { RegistrationInput } from './user-validation';

const EMPTY_FORM: RegistrationInput = {
  firstName: '',
  lastName: '',
  email: '',
  password: '',
  dateOfBirth: '',
  gender: '',
  country: '',
  street: '',
  streetNumber: '',
};

function registrationErrorMessage(status: number): string {
  switch (status) {
    case 409:
      return 'Nalog sa ovom email adresom već postoji.';

    case 400:
    case 413:
      return 'Proveri unete podatke.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Registracija nije uspela. Pokušaj ponovo.';
  }
}

export function RegisterPage() {
  const session = useAuthSession();

  const [form, setForm] = useState<RegistrationInput>(EMPTY_FORM);
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registered, setRegistered] = useState(false);

  function updateField(field: keyof RegistrationInput, value: string): void {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function submitRegistration(): Promise<void> {
    const validationError = validateRegistration(form, passwordConfirmation);

    if (validationError !== null) {
      setError(validationError);
      return;
    }

    setPending(true);
    setError(null);

    try {
      const result = await register(form);

      if (result.ok) {
        setRegistered(true);
        setForm(EMPTY_FORM);
        setPasswordConfirmation('');
      } else {
        setError(registrationErrorMessage(result.status));
      }
    } catch {
      setError('Registracija nije uspela. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  if (session !== null) {
    return <Navigate to="/" replace />;
  }

  if (registered) {
    return (
      <section className="auth-card" aria-labelledby="register-success-title">
        <h1 id="register-success-title">Nalog je kreiran</h1>

        <p className="auth-success" role="status">
          Registracija je uspešna. Sada se možeš prijaviti.
        </p>

        <Link className="primary-button" to="/login">
          Idi na prijavu
        </Link>
      </section>
    );
  }

  return (
    <section className="auth-card" aria-labelledby="register-title">
      <h1 id="register-title">Registracija</h1>
      <p className="auth-subtitle">Napravi nalog ribolovca</p>

      <form
        className="auth-form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();

          if (!pending) {
            void submitRegistration();
          }
        }}
      >
        <ProfileFields idPrefix="register" value={form} disabled={pending} onChange={updateField} />

        <label htmlFor="register-password">Lozinka</label>
        <input
          id="register-password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={(event) => {
            updateField('password', event.target.value);
          }}
          minLength={LIMITS.passwordMin}
          maxLength={LIMITS.passwordMax}
          disabled={pending}
          required
        />

        <label htmlFor="register-password-confirmation">Potvrda lozinke</label>
        <input
          id="register-password-confirmation"
          type="password"
          autoComplete="new-password"
          value={passwordConfirmation}
          onChange={(event) => {
            setPasswordConfirmation(event.target.value);
          }}
          maxLength={LIMITS.passwordMax}
          disabled={pending}
          required
        />

        {error !== null && (
          <p className="auth-error" role="alert">
            {error}
          </p>
        )}

        <button className="primary-button" type="submit" disabled={pending}>
          {pending ? 'Registracija...' : 'Registruj se'}
        </button>

        <p className="auth-switch">
          Već imaš nalog? <Link to="/login">Prijavi se</Link>
        </p>
      </form>
    </section>
  );
}
