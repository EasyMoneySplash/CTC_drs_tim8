import { useSyncExternalStore } from 'react';

import { getAuthSession, subscribeAuthSession } from '../../shared/auth-session';

export function useAuthSession() {
  return useSyncExternalStore(subscribeAuthSession, getAuthSession);
}
