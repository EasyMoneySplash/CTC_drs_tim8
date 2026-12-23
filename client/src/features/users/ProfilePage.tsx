import { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router';

import { useAuthSession } from '../auth/use-auth-session';

import { AuthorRequestPanel } from './AuthorRequestPanel';
import { ProfileFields } from './ProfileFields';
import { ROLE_LABELS } from './user-roles';
import {
  deleteProfileImage,
  getMe,
  profileImageUrl,
  updateMe,
  uploadProfileImage,
} from './users-api';
import type { PublicUser } from './users-api';
import {
  IMAGE_TYPES,
  LIMITS,
  validateImage,
  validateNewPassword,
  validateProfile,
} from './user-validation';
import type { ProfileInput } from './user-validation';

function toProfileInput(user: PublicUser): ProfileInput {
  return {
    firstName: user.firstName,
    lastName: user.lastName,
    email: user.email,
    dateOfBirth: user.dateOfBirth,
    gender: user.gender,
    country: user.country,
    street: user.street,
    streetNumber: user.streetNumber,
  };
}

function profileErrorMessage(status: number): string {
  switch (status) {
    case 409:
      return 'Nalog sa ovom email adresom već postoji.';

    case 403:
      return 'Trenutna lozinka nije ispravna.';

    case 400:
    case 413:
      return 'Proveri unete podatke.';

    case 415:
      return 'Slika mora biti PNG, JPEG ili WEBP do 1 MB.';

    case 503:
    case 0:
      return 'Servis trenutno nije dostupan. Pokušaj ponovo.';

    default:
      return 'Čuvanje nije uspelo. Pokušaj ponovo.';
  }
}

export function ProfilePage() {
  const session = useAuthSession();

  const [user, setUser] = useState<PublicUser | null>(null);
  const [form, setForm] = useState<ProfileInput | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const signedIn = session !== null;

  useEffect(() => {
    if (!signedIn) {
      return;
    }

    let active = true;

    void getMe().then((result) => {
      if (!active) {
        return;
      }

      if (result.ok) {
        setUser(result.data);
        setForm(toProfileInput(result.data));
      } else {
        setLoadError('Profil trenutno nije moguće učitati.');
      }
    });

    return () => {
      active = false;
    };
  }, [signedIn]);

  function showUser(updated: PublicUser, successMessage: string): void {
    setUser(updated);
    setForm(toProfileInput(updated));
    setMessage(successMessage);
  }

  async function runAction(action: () => Promise<void>): Promise<void> {
    setPending(true);
    setError(null);
    setMessage(null);

    try {
      await action();
    } catch {
      setError('Čuvanje nije uspelo. Pokušaj ponovo.');
    } finally {
      setPending(false);
    }
  }

  async function saveProfile(current: ProfileInput): Promise<void> {
    const changePassword = newPassword !== '' || currentPassword !== '';

    const validationError =
      validateProfile(current) ??
      (changePassword ? validateNewPassword(newPassword, passwordConfirmation) : null) ??
      (changePassword && currentPassword === '' ? 'Unesi trenutnu lozinku.' : null);

    if (validationError !== null) {
      setError(validationError);
      setMessage(null);
      return;
    }

    await runAction(async () => {
      const result = await updateMe(
        current,
        changePassword ? { currentPassword, newPassword } : null,
      );

      if (result.ok) {
        showUser(result.data, 'Profil je sačuvan.');
        setCurrentPassword('');
        setNewPassword('');
        setPasswordConfirmation('');
      } else {
        setError(profileErrorMessage(result.status));
      }
    });
  }

  async function changeImage(file: File): Promise<void> {
    const validationError = validateImage(file);

    if (validationError !== null) {
      setError(validationError);
      setMessage(null);
      return;
    }

    await runAction(async () => {
      const result = await uploadProfileImage(file);

      if (result.ok) {
        showUser(result.data, 'Slika profila je sačuvana.');
      } else {
        setError(profileErrorMessage(result.status));
      }
    });
  }

  async function removeImage(): Promise<void> {
    await runAction(async () => {
      const result = await deleteProfileImage();

      if (result.ok) {
        showUser(result.data, 'Slika profila je uklonjena.');
      } else {
        setError(profileErrorMessage(result.status));
      }
    });
  }

  if (!signedIn) {
    return <Navigate to="/login" replace />;
  }

  if (loadError !== null) {
    return (
      <section className="auth-card">
        <h1>Moj profil</h1>
        <p className="auth-error" role="alert">
          {loadError}
        </p>
      </section>
    );
  }

  if (user === null || form === null) {
    return (
      <section className="auth-card">
        <h1>Moj profil</h1>
        <p role="status">Učitavanje...</p>
      </section>
    );
  }

  const imageUrl = profileImageUrl(user);
  const currentForm = form;

  return (
    <section className="auth-card profile-card" aria-labelledby="profile-title">
      <h1 id="profile-title">Moj profil</h1>

      <div className="profile-summary">
        {imageUrl === null ? (
          <div className="profile-avatar profile-avatar-empty" aria-hidden="true">
            {user.firstName.charAt(0)}
            {user.lastName.charAt(0)}
          </div>
        ) : (
          <img className="profile-avatar" src={imageUrl} alt="Slika profila" />
        )}

        <div>
          <p className="profile-name">
            {user.firstName} {user.lastName}
          </p>
          <p className="auth-subtitle">
            {ROLE_LABELS[user.role]} · član od{' '}
            {new Date(user.createdAt).toLocaleDateString('sr-RS')}
          </p>
        </div>
      </div>

      {user.role === 'admin' && (
        <div className="profile-admin-links">
          <Link className="secondary-button profile-admin-link" to="/admin/users">
            Upravljanje korisnicima
          </Link>
          <Link className="secondary-button profile-admin-link" to="/admin/author-requests">
            Zahtevi za ulogu autora
          </Link>
        </div>
      )}

      <div className="profile-image-actions">
        <label className="secondary-button" htmlFor="profile-image">
          Promeni sliku
        </label>
        <input
          id="profile-image"
          className="visually-hidden"
          type="file"
          accept={IMAGE_TYPES.join(',')}
          disabled={pending}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = '';

            if (file !== undefined && !pending) {
              void changeImage(file);
            }
          }}
        />

        {imageUrl !== null && (
          <button
            className="secondary-button"
            type="button"
            disabled={pending}
            onClick={() => {
              void removeImage();
            }}
          >
            Ukloni sliku
          </button>
        )}
      </div>

      <form
        className="auth-form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();

          if (!pending) {
            void saveProfile(currentForm);
          }
        }}
      >
        <ProfileFields
          idPrefix="profile"
          value={currentForm}
          disabled={pending}
          onChange={(field, value) => {
            setForm({ ...currentForm, [field]: value });
          }}
        />

        <h2 className="profile-section-title">Promena lozinke (opciono)</h2>

        <label htmlFor="profile-current-password">Trenutna lozinka</label>
        <input
          id="profile-current-password"
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(event) => {
            setCurrentPassword(event.target.value);
          }}
          maxLength={LIMITS.passwordMax}
          disabled={pending}
        />

        <label htmlFor="profile-new-password">Nova lozinka</label>
        <input
          id="profile-new-password"
          type="password"
          autoComplete="new-password"
          value={newPassword}
          onChange={(event) => {
            setNewPassword(event.target.value);
          }}
          maxLength={LIMITS.passwordMax}
          disabled={pending}
        />

        <label htmlFor="profile-password-confirmation">Potvrda nove lozinke</label>
        <input
          id="profile-password-confirmation"
          type="password"
          autoComplete="new-password"
          value={passwordConfirmation}
          onChange={(event) => {
            setPasswordConfirmation(event.target.value);
          }}
          maxLength={LIMITS.passwordMax}
          disabled={pending}
        />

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

        <button className="primary-button" type="submit" disabled={pending}>
          {pending ? 'Čuvanje...' : 'Sačuvaj izmene'}
        </button>
      </form>

      {user.role === 'angler' && <AuthorRequestPanel />}
    </section>
  );
}
