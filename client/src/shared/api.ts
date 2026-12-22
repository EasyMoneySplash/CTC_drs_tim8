import { clearAuthSession, getAccessToken } from './auth-session';

export type ApiResult<T> = { ok: true; data: T } | { ok: false; code: string; status: number };

export type Decoder<T> = (value: unknown) => T | undefined;

export async function requestJson<T>(
  path: string,
  decode: Decoder<T>,
  init?: RequestInit,
  options: { includeAuth?: boolean } = {},
): Promise<ApiResult<T>> {
  if (
    !path.startsWith('/api/') ||
    path.includes('\\') ||
    !new URL(path, 'https://ctc.invalid').pathname.startsWith('/api/')
  ) {
    return { ok: false, code: 'invalid_path', status: 0 };
  }

  try {
    const token = options.includeAuth === false ? null : getAccessToken();

    let requestInit = init;

    if (token !== null || init?.headers !== undefined) {
      const headers = new Headers(init?.headers);

      headers.delete('Authorization');

      if (token !== null) {
        headers.set('Authorization', `Bearer ${token}`);
      }

      requestInit = {
        ...init,
        headers,
      };
    }

    const response = await fetch(path, {
      ...requestInit,
      redirect: 'error',
      cache: 'no-store',
    });

    if (!response.ok) {
      if (response.status === 401 && token !== null) {
        clearAuthSession(token);
      }

      return {
        ok: false,
        code: 'http_error',
        status: response.status,
      };
    }

    const body: unknown = await response.json();
    const data = decode(body);

    if (data === undefined) {
      return {
        ok: false,
        code: 'invalid_response',
        status: response.status,
      };
    }

    return { ok: true, data };
  } catch {
    return {
      ok: false,
      code: 'request_failed',
      status: 0,
    };
  }
}
