import { requestJson } from '../../shared/api';
import type { ApiResult } from '../../shared/api';

import { clearAuthSession, getAccessToken, setAuthSession } from '../../shared/auth-session';

export interface LoginResponse {
  accessToken: string;
  expiresIn: number;
}

export interface LogoutResponse {
  message: string;
}

function decodeLogin(value: unknown): LoginResponse | undefined {
  if (
    typeof value !== 'object' ||
    value === null ||
    !('access_token' in value) ||
    !('token_type' in value) ||
    !('expires_in' in value)
  ) {
    return undefined;
  }

  const accessToken = value.access_token;
  const expiresIn = value.expires_in;

  if (
    typeof accessToken !== 'string' ||
    accessToken.length > 4096 ||
    !/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(accessToken) ||
    value.token_type !== 'Bearer' ||
    typeof expiresIn !== 'number' ||
    !Number.isSafeInteger(expiresIn) ||
    expiresIn <= 0 ||
    expiresIn > 86400
  ) {
    return undefined;
  }

  return {
    accessToken,
    expiresIn,
  };
}

function decodeLogout(value: unknown): LogoutResponse | undefined {
  if (
    typeof value !== 'object' ||
    value === null ||
    !('message' in value) ||
    typeof value.message !== 'string'
  ) {
    return undefined;
  }

  return { message: value.message };
}

export async function login(email: string, password: string): Promise<ApiResult<LoginResponse>> {
  const result = await requestJson(
    '/api/auth/login',
    decodeLogin,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password }),
    },
    { includeAuth: false },
  );

  if (result.ok) {
    setAuthSession(result.data.accessToken, result.data.expiresIn);
  }

  return result;
}

export async function logout(): Promise<ApiResult<LogoutResponse>> {
  const token = getAccessToken();

  if (token === null) {
    clearAuthSession();

    return {
      ok: true,
      data: { message: 'Logged out successfully.' },
    };
  }

  const result = await requestJson('/api/auth/logout', decodeLogout, { method: 'POST' });

  if (result.ok) {
    clearAuthSession(token);
    return result;
  }

  if (result.status === 401) {
    clearAuthSession(token);

    return {
      ok: true,
      data: { message: 'Logged out successfully.' },
    };
  }

  return result;
}
