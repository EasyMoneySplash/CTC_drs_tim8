import { requestJson } from '../../shared/api';
import type { ApiResult } from '../../shared/api';

import { readString } from './users-api';

export type AuthorRequestStatus = 'pending' | 'approved' | 'rejected';

export type AuthorDecision = 'approve' | 'reject';

export const MAX_REJECTION_REASON_LENGTH = 1000;

export interface AuthorRequest {
  id: string;
  status: AuthorRequestStatus;
  rejectionReason: string | null;
  createdAt: string;
  decidedAt: string | null;
  user: {
    id: string;
    firstName: string;
    lastName: string;
    email: string;
  };
}

function isStatus(value: string): value is AuthorRequestStatus {
  return value === 'pending' || value === 'approved' || value === 'rejected';
}

function readNullableString(value: object, key: string): string | null | undefined {
  const field: unknown = Reflect.get(value, key);

  return field === null || typeof field === 'string' ? field : undefined;
}

export function decodeAuthorRequest(value: unknown): AuthorRequest | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const user: unknown = Reflect.get(value, 'user');

  if (typeof user !== 'object' || user === null) {
    return undefined;
  }

  const id = readString(value, 'id');
  const status = readString(value, 'status');
  const createdAt = readString(value, 'created_at');
  const rejectionReason = readNullableString(value, 'rejection_reason');
  const decidedAt = readNullableString(value, 'decided_at');
  const userId = readString(user, 'id');
  const firstName = readString(user, 'first_name');
  const lastName = readString(user, 'last_name');
  const email = readString(user, 'email');

  if (
    id === undefined ||
    status === undefined ||
    !isStatus(status) ||
    createdAt === undefined ||
    rejectionReason === undefined ||
    decidedAt === undefined ||
    userId === undefined ||
    firstName === undefined ||
    lastName === undefined ||
    email === undefined
  ) {
    return undefined;
  }

  return {
    id,
    status,
    rejectionReason,
    createdAt,
    decidedAt,
    user: { id: userId, firstName, lastName, email },
  };
}

export function decodeAuthorRequestList(value: unknown): AuthorRequest[] | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const items: unknown = Reflect.get(value, 'requests');

  if (!Array.isArray(items)) {
    return undefined;
  }

  const entries: readonly unknown[] = items;
  const requests: AuthorRequest[] = [];

  for (const entry of entries) {
    const request = decodeAuthorRequest(entry);

    if (request === undefined) {
      return undefined;
    }

    requests.push(request);
  }

  return requests;
}

export function decodeMyAuthorRequest(value: unknown): AuthorRequest | null | undefined {
  if (typeof value !== 'object' || value === null || !('request' in value)) {
    return undefined;
  }

  return value.request === null ? null : decodeAuthorRequest(value.request);
}

export function getMyAuthorRequest(): Promise<ApiResult<AuthorRequest | null>> {
  return requestJson('/api/users/me/author-requests', (value) => {
    const decoded = decodeMyAuthorRequest(value);

    return decoded === undefined ? undefined : { request: decoded };
  }).then((result) => (result.ok ? { ok: true, data: result.data.request } : result));
}

export function createAuthorRequest(): Promise<ApiResult<AuthorRequest>> {
  return requestJson('/api/users/me/author-requests', decodeAuthorRequest, { method: 'POST' });
}

export function listAuthorRequests(
  status: AuthorRequestStatus | null = null,
): Promise<ApiResult<AuthorRequest[]>> {
  const query = status === null ? '' : `?status=${status}`;

  return requestJson(`/api/admin/author-requests${query}`, decodeAuthorRequestList);
}

export function decideAuthorRequest(
  requestId: string,
  decision: AuthorDecision,
  reason: string | null = null,
): Promise<ApiResult<AuthorRequest>> {
  return requestJson(
    `/api/admin/author-requests/${encodeURIComponent(requestId)}`,
    decodeAuthorRequest,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(
        decision === 'approve' ? { decision } : { decision, reason: reason?.trim() ?? '' },
      ),
    },
  );
}
