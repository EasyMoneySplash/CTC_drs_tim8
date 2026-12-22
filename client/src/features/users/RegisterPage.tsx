import { useState } from 'react';
import { Link, Navigate } from 'react-router';

import { useAuthSession } from '../auth/use-auth-session';

import { register } from './users-api';
import {
  GENDERS,
  LIMITS,
  MIN_DATE_OF_BIRTH,
  utcToday,
  validateRegistration,
} from './user-validation';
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
        <label htmlFor="register-first-name">Ime</label>
        <input
          id="register-first-name"
          autoComplete="given-name"
          value={form.firstName}
          onChange={(event) => {
            updateField('firstName', event.target.value);
          }}
          maxLength={LIMITS.name}
          disabled={pending}
          required
        />

        <label htmlFor="register-last-name">Prezime</label>
        <input
          id="register-last-name"
          autoComplete="family-name"
          value={form.lastName}
          onChange={(event) => {
            updateField('lastName', event.target.value);
          }}
          maxLength={LIMITS.name}
          disabled={pending}
          required
        />

        <label htmlFor="register-email">Email adresa</label>
        <input
          id="register-email"
          type="email"
          autoComplete="email"
          placeholder="korisnik@example.com"
          value={form.email}
          onChange={(event) => {
            updateField('email', event.target.value);
          }}
          maxLength={LIMITS.email}
          disabled={pending}
          required
        />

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

        <label htmlFor="register-date-of-birth">Datum rođenja</label>
        <input
          id="register-date-of-birth"
          type="date"
          autoComplete="bday"
          value={form.dateOfBirth}
          onChange={(event) => {
            updateField('dateOfBirth', event.target.value);
          }}
          min={MIN_DATE_OF_BIRTH}
          max={utcToday()}
          disabled={pending}
          required
        />

        <label htmlFor="register-gender">Pol</label>
        <select
          id="register-gender"
          value={form.gender}
          onChange={(event) => {
            updateField('gender', event.target.value);
          }}
          disabled={pending}
          required
        >
          <option value="">Izaberi...</option>

          {GENDERS.map((gender) => (
            <option key={gender.value} value={gender.value}>
              {gender.label}
            </option>
          ))}
        </select>

        <label htmlFor="register-country">Država</label>
        <input
          id="register-country"
          autoComplete="country-name"
          value={form.country}
          onChange={(event) => {
            updateField('country', event.target.value);
          }}
          maxLength={LIMITS.country}
          disabled={pending}
          required
        />

        <label htmlFor="register-street">Ulica</label>
        <input
          id="register-street"
          autoComplete="address-line1"
          value={form.street}
          onChange={(event) => {
            updateField('street', event.target.value);
          }}
          maxLength={LIMITS.street}
          disabled={pending}
          required
        />

        <label htmlFor="register-street-number">Broj</label>
        <input
          id="register-street-number"
          value={form.streetNumber}
          onChange={(event) => {
            updateField('streetNumber', event.target.value);
          }}
          maxLength={LIMITS.streetNumber}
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
