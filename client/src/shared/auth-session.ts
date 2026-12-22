export type AuthSession = Readonly<{
  accessToken: string;
  expiresAt: number;
}>;

let session: AuthSession | null = null;
let expiryTimer: ReturnType<typeof setTimeout> | undefined;

const listeners = new Set<() => void>();

function notifyListeners(): void {
  for (const listener of listeners) {
    listener();
  }
}

export function subscribeAuthSession(listener: () => void): () => void {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
}

export function getAuthSession(): AuthSession | null {
  return session;
}

export function getAccessToken(): string | null {
  return session !== null && session.expiresAt > Date.now() ? session.accessToken : null;
}

export function setAuthSession(accessToken: string, expiresIn: number): void {
  clearTimeout(expiryTimer);

  session = {
    accessToken,
    expiresAt: Date.now() + expiresIn * 1000,
  };

  expiryTimer = setTimeout(() => {
    clearAuthSession(accessToken);
  }, expiresIn * 1000);

  notifyListeners();
}

export function clearAuthSession(expectedToken?: string): void {
  if (session === null || (expectedToken !== undefined && session.accessToken !== expectedToken)) {
    return;
  }

  clearTimeout(expiryTimer);
  expiryTimer = undefined;
  session = null;

  notifyListeners();
}
