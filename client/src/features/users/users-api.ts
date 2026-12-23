import { requestJson } from '../../shared/api';
import type { ApiResult } from '../../shared/api';

import type { ProfileInput, RegistrationInput } from './user-validation';

export type UserRole = 'angler' | 'author' | 'admin';

export interface PublicUser {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  dateOfBirth: string;
  gender: string;
  country: string;
  street: string;
  streetNumber: string;
  profileImageKey: string | null;
  role: UserRole;
  createdAt: string;
}

export function readString(value: object, key: string): string | undefined {
  const field: unknown = Reflect.get(value, key);

  return typeof field === 'string' ? field : undefined;
}

function isUserRole(value: string): value is UserRole {
  return value === 'angler' || value === 'author' || value === 'admin';
}

export function decodeUser(value: unknown): PublicUser | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const id = readString(value, 'id');
  const firstName = readString(value, 'first_name');
  const lastName = readString(value, 'last_name');
  const email = readString(value, 'email');
  const dateOfBirth = readString(value, 'date_of_birth');
  const gender = readString(value, 'gender');
  const country = readString(value, 'country');
  const street = readString(value, 'street');
  const streetNumber = readString(value, 'street_number');
  const role = readString(value, 'role');
  const createdAt = readString(value, 'created_at');
  const profileImageKey: unknown = Reflect.get(value, 'profile_image_key');

  if (
    id === undefined ||
    firstName === undefined ||
    lastName === undefined ||
    email === undefined ||
    dateOfBirth === undefined ||
    gender === undefined ||
    country === undefined ||
    street === undefined ||
    streetNumber === undefined ||
    createdAt === undefined ||
    role === undefined ||
    !isUserRole(role) ||
    (profileImageKey !== null && typeof profileImageKey !== 'string')
  ) {
    return undefined;
  }

  return {
    id,
    firstName,
    lastName,
    email,
    dateOfBirth,
    gender,
    country,
    street,
    streetNumber,
    profileImageKey,
    role,
    createdAt,
  };
}

export async function register(input: RegistrationInput): Promise<ApiResult<PublicUser>> {
  return requestJson(
    '/api/auth/register',
    decodeUser,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        first_name: input.firstName.trim(),
        last_name: input.lastName.trim(),
        email: input.email.trim().toLowerCase(),
        password: input.password,
        date_of_birth: input.dateOfBirth,
        gender: input.gender,
        country: input.country.trim(),
        street: input.street.trim(),
        street_number: input.streetNumber.trim(),
      }),
    },
    { includeAuth: false },
  );
}

export interface PasswordChange {
  currentPassword: string;
  newPassword: string;
}

export function getMe(): Promise<ApiResult<PublicUser>> {
  return requestJson('/api/users/me', decodeUser);
}

export function updateMe(
  input: ProfileInput,
  passwordChange: PasswordChange | null = null,
): Promise<ApiResult<PublicUser>> {
  return requestJson('/api/users/me', decodeUser, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      first_name: input.firstName.trim(),
      last_name: input.lastName.trim(),
      email: input.email.trim().toLowerCase(),
      date_of_birth: input.dateOfBirth,
      gender: input.gender,
      country: input.country.trim(),
      street: input.street.trim(),
      street_number: input.streetNumber.trim(),
      ...(passwordChange === null
        ? {}
        : {
            current_password: passwordChange.currentPassword,
            new_password: passwordChange.newPassword,
          }),
    }),
  });
}

export function uploadProfileImage(file: File): Promise<ApiResult<PublicUser>> {
  return requestJson('/api/users/me/image', decodeUser, {
    method: 'PUT',
    headers: {
      'Content-Type': file.type,
    },
    body: file,
  });
}

export function deleteProfileImage(): Promise<ApiResult<PublicUser>> {
  return requestJson('/api/users/me/image', decodeUser, { method: 'DELETE' });
}

export function profileImageUrl(user: PublicUser): string | null {
  if (user.profileImageKey === null) {
    return null;
  }

  return `/api/users/${encodeURIComponent(user.id)}/image?v=${encodeURIComponent(user.profileImageKey)}`;
}

export interface MessageResponse {
  message: string;
}

export function decodeMessage(value: unknown): MessageResponse | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const message = readString(value, 'message');

  return message === undefined ? undefined : { message };
}

export function decodeUserList(value: unknown): PublicUser[] | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const items: unknown = Reflect.get(value, 'users');

  if (!Array.isArray(items)) {
    return undefined;
  }

  const entries: readonly unknown[] = items;
  const users: PublicUser[] = [];

  for (const entry of entries) {
    const user = decodeUser(entry);

    if (user === undefined) {
      return undefined;
    }

    users.push(user);
  }

  return users;
}

export function listUsers(): Promise<ApiResult<PublicUser[]>> {
  return requestJson('/api/admin/users', decodeUserList);
}

export function deleteUser(userId: string): Promise<ApiResult<MessageResponse>> {
  return requestJson(`/api/admin/users/${encodeURIComponent(userId)}`, decodeMessage, {
    method: 'DELETE',
  });
}
