import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  decodeMessage,
  decodeUser,
  decodeUserList,
  deleteProfileImage,
  deleteUser,
  getMe,
  listUsers,
  profileImageUrl,
  register,
  updateMe,
  uploadProfileImage,
} from './users-api';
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

function jsonBody(init: RequestInit | undefined): unknown {
  return typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
}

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

describe('profile API', () => {
  afterEach(() => {
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  const profile = {
    firstName: ' Mika ',
    lastName: 'Mikić',
    email: ' Mika@Example.com ',
    dateOfBirth: '1999-01-31',
    gender: 'female',
    country: 'Srbija',
    street: 'Zmaj Jovina',
    streetNumber: '3',
  };

  it('loads the current user with the access token', async () => {
    setAuthSession('header.payload.signature', 60);

    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json(validUser));

    vi.stubGlobal('fetch', fetchMock);

    expect((await getMe()).ok).toBe(true);
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/users/me');
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get('Authorization')).toBe(
      'Bearer header.payload.signature',
    );
  });

  it('updates the profile without a password change', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json(validUser));

    vi.stubGlobal('fetch', fetchMock);

    await updateMe(profile);

    const init = fetchMock.mock.calls[0]?.[1];

    expect(init?.method).toBe('PATCH');
    expect(jsonBody(init)).toEqual({
      first_name: 'Mika',
      last_name: 'Mikić',
      email: 'mika@example.com',
      date_of_birth: '1999-01-31',
      gender: 'female',
      country: 'Srbija',
      street: 'Zmaj Jovina',
      street_number: '3',
    });
  });

  it('updates the profile with a password change', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json(validUser));

    vi.stubGlobal('fetch', fetchMock);

    await updateMe(profile, { currentPassword: 'OldPassword1', newPassword: 'NewPassword1' });

    expect(jsonBody(fetchMock.mock.calls[0]?.[1])).toMatchObject({
      current_password: 'OldPassword1',
      new_password: 'NewPassword1',
    });
  });

  it('uploads and deletes the profile image', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockImplementation(() => Promise.resolve(Response.json(validUser)));
    const file = new File([new Uint8Array(4)], 'slika.webp', { type: 'image/webp' });

    vi.stubGlobal('fetch', fetchMock);

    await uploadProfileImage(file);
    await deleteProfileImage();

    const upload = fetchMock.mock.calls[0]?.[1];

    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/users/me/image');
    expect(upload?.method).toBe('PUT');
    expect(upload?.body).toBe(file);
    expect(new Headers(upload?.headers).get('Content-Type')).toBe('image/webp');
    expect(fetchMock.mock.calls[1]?.[1]?.method).toBe('DELETE');
  });

  it('builds the profile image URL', () => {
    const decoded = decodeUser(validUser);

    expect(decoded).toBeDefined();

    if (decoded !== undefined) {
      expect(profileImageUrl(decoded)).toBeNull();
      expect(profileImageUrl({ ...decoded, profileImageKey: 'abc' })).toBe(
        `/api/users/${validUser.id}/image?v=abc`,
      );
    }
  });
});

describe('admin API', () => {
  afterEach(() => {
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('lists users with the access token', async () => {
    setAuthSession('header.payload.signature', 60);

    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(Response.json({ users: [validUser, { ...validUser, role: 'admin' }] }));

    vi.stubGlobal('fetch', fetchMock);

    const result = await listUsers();

    expect(result.ok && result.data.map((user) => user.role)).toEqual(['angler', 'admin']);
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/admin/users');
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get('Authorization')).toBe(
      'Bearer header.payload.signature',
    );
  });

  it('deletes a user by id', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(Response.json({ message: 'User deleted successfully.' }));

    vi.stubGlobal('fetch', fetchMock);

    const result = await deleteUser(validUser.id);

    expect(result).toEqual({ ok: true, data: { message: 'User deleted successfully.' } });
    expect(fetchMock.mock.calls[0]?.[0]).toBe(`/api/admin/users/${validUser.id}`);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe('DELETE');
  });

  it.each([null, 'text', {}, { users: 'x' }, { users: [{ ...validUser, role: 'owner' }] }])(
    'rejects an invalid user list %#',
    (body) => {
      expect(decodeUserList(body)).toBeUndefined();
    },
  );

  it('decodes an empty user list', () => {
    expect(decodeUserList({ users: [] })).toEqual([]);
  });

  it.each([null, 'text', {}, { message: 1 }])('rejects an invalid message %#', (body) => {
    expect(decodeMessage(body)).toBeUndefined();
  });
});
