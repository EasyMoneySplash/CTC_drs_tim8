import { afterEach, describe, expect, it, vi } from 'vitest';

import { decodeUser, register } from './users-api';
import type { RegistrationInput } from './user-validation';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';

const input: RegistrationInput = {
  firstName: ' Pera ',
  lastName: 'Perić',
  email: ' Pera@Example.com ',
  password: 'ExamplePassword123!',
  dateOfBirth: '2000-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Bulevar oslobođenja',
  streetNumber: '12a',
};

const validUser = {
  id: '6f1c9f5e-3f43-4f3e-9d43-0b7d6f2a1c11',
  first_name: 'Pera',
  last_name: 'Perić',
  email: 'pera@example.com',
  date_of_birth: '2000-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Bulevar oslobođenja',
  street_number: '12a',
  profile_image_key: null,
  role: 'angler',
  created_at: '2026-12-22T10:30:00+00:00',
};

describe('users API', () => {
  afterEach(() => {
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('registers a user', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(validUser, { status: 201 }));

    vi.stubGlobal('fetch', fetchMock);

    const result = await register(input);

    expect(result).toEqual({
      ok: true,
      data: {
        id: validUser.id,
        firstName: 'Pera',
        lastName: 'Perić',
        email: 'pera@example.com',
        dateOfBirth: '2000-05-17',
        gender: 'male',
        country: 'Srbija',
        street: 'Bulevar oslobođenja',
        streetNumber: '12a',
        profileImageKey: null,
        role: 'angler',
        createdAt: validUser.created_at,
      },
    });

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/register',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          first_name: 'Pera',
          last_name: 'Perić',
          email: 'pera@example.com',
          password: 'ExamplePassword123!',
          date_of_birth: '2000-05-17',
          gender: 'male',
          country: 'Srbija',
          street: 'Bulevar oslobođenja',
          street_number: '12a',
        }),
      }),
    );
  });

  it('does not send an existing access token', async () => {
    setAuthSession('header.payload.signature', 60);

    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(Response.json(validUser, { status: 201 }));

    vi.stubGlobal('fetch', fetchMock);

    await register(input);

    const init = fetchMock.mock.calls[0]?.[1];

    expect(new Headers(init?.headers).has('Authorization')).toBe(false);
  });

  it('returns the HTTP status for a duplicate email', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 409 })));

    expect(await register(input)).toEqual({
      ok: false,
      code: 'http_error',
      status: 409,
    });
  });

  it('accepts a user with a profile image', () => {
    expect(decodeUser({ ...validUser, profile_image_key: 'image-key' })?.profileImageKey).toBe(
      'image-key',
    );
  });

  it.each([
    null,
    'invalid',
    {},
    { ...validUser, id: 1 },
    { ...validUser, first_name: undefined },
    { ...validUser, last_name: null },
    { ...validUser, email: false },
    { ...validUser, date_of_birth: 2000 },
    { ...validUser, gender: undefined },
    { ...validUser, country: undefined },
    { ...validUser, street: undefined },
    { ...validUser, street_number: 12 },
    { ...validUser, created_at: undefined },
    { ...validUser, role: undefined },
    { ...validUser, role: 'superuser' },
    { ...validUser, profile_image_key: 123 },
  ])('rejects an invalid user response', (body) => {
    expect(decodeUser(body)).toBeUndefined();
  });
});
