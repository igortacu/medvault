// External sign-in providers (OK.ru, Google) and the accounts linked to them.
// Signing in with a provider is a full-page redirect (`externalLoginUrl`), not a
// fetch: the browser goes to the provider and comes back to /login with either a
// code challenge or a result word in the URL fragment (see readLoginReturn).

import { ApiError, rateLimitedFrom } from './errors';
import type { Challenge } from './authService';

const BASE_URL: string =
  (import.meta as unknown as { env?: Record<string, string> }).env
    ?.VITE_API_BASE_URL || '/api/v1';

const IS_MOCK = import.meta.env.MODE === 'mock';

export type Provider = 'ok' | 'google';

const PROVIDERS: readonly Provider[] = ['ok', 'google'];

export const asProvider = (value: string | null): Provider | null =>
  PROVIDERS.includes(value as Provider) ? (value as Provider) : null;

/** How a provider is named in messages and on its button (not translated). */
export const PROVIDER_NAMES: Record<Provider, string> = {
  ok: 'OK',
  google: 'Google',
};

export interface LinkedIdentity {
  provider: Provider;
  linkedAt: string;
}

/** Outcome words the backend's OAuth callback puts in the URL. */
export type ExternalResult =
  | 'linked'
  | 'taken'
  | 'already_linked'
  | 'cancelled'
  | 'expired'
  | 'error'
  | 'not_linked'
  | 'locked';

const RESULTS: readonly ExternalResult[] = [
  'linked',
  'taken',
  'already_linked',
  'cancelled',
  'expired',
  'error',
  'not_linked',
  'locked',
];

export const asExternalResult = (
  value: string | null
): ExternalResult | null =>
  RESULTS.includes(value as ExternalResult) ? (value as ExternalResult) : null;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    credentials: 'include',
    ...init,
  });
  if (!res.ok) {
    if (res.status === 429) throw rateLimitedFrom(res);
    throw new ApiError(`Request failed: ${path} (${res.status})`, res.status);
  }
  if (res.status === 204) return null as T;
  return res.json() as Promise<T>;
}

export function externalLoginUrl(provider: Provider): string {
  return `${BASE_URL}/auth/oauth/${provider}/login`;
}

/**
 * What the provider round trip left in /login's fragment: a challenge to finish
 * with the emailed code, or a result word to explain why it stopped, and which
 * provider it was about.
 */
export function readLoginReturn(hash: string): {
  challenge: Challenge | null;
  result: ExternalResult | null;
  provider: Provider | null;
} {
  const params = new URLSearchParams(hash.replace(/^#/, ''));
  const challengeId = params.get('challenge');
  return {
    challenge: challengeId
      ? { challengeId, expiresIn: 300, sentTo: params.get('sent_to') }
      : null,
    result: asExternalResult(params.get('oauth')),
    provider: asProvider(params.get('provider')),
  };
}

/**
 * The pending "sign up with <provider>" token the callback left in /signup's
 * fragment, and the provider it came from.
 */
export function readSignupReturn(hash: string): {
  token: string | null;
  provider: Provider | null;
} {
  const params = new URLSearchParams(hash.replace(/^#/, ''));
  const token = params.get('oauth_signup');
  return {
    token: token && /^[A-Za-z0-9_-]{20,64}$/.test(token) ? token : null,
    provider: asProvider(params.get('provider')),
  };
}

/** What the provider shared, to pre-fill the sign-up form. */
export interface SignupPrefill {
  provider: Provider;
  firstName: string | null;
  lastName: string | null;
  /** YYYY-MM-DD */
  dateOfBirth: string | null;
}

export const identityApi = {
  /** null when the pending sign-up has expired or was already used. */
  async pendingSignup(token: string): Promise<SignupPrefill | null> {
    try {
      const res = await request<{
        provider: Provider;
        first_name: string | null;
        last_name: string | null;
        date_of_birth: string | null;
      }>(`/auth/oauth/signup/${encodeURIComponent(token)}`);
      return {
        provider: res.provider,
        firstName: res.first_name,
        lastName: res.last_name,
        dateOfBirth: res.date_of_birth,
      };
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) return null;
      throw err;
    }
  },

  async providers(): Promise<Provider[]> {
    if (IS_MOCK) return [];
    const res = await request<{ providers: string[] }>('/auth/oauth/providers');
    return res.providers.filter((p): p is Provider => asProvider(p) !== null);
  },

  async list(): Promise<LinkedIdentity[]> {
    if (IS_MOCK) return [];
    const rows =
      await request<{ provider: Provider; linked_at: string }[]>(
        '/auth/identities'
      );
    return rows.map((r) => ({ provider: r.provider, linkedAt: r.linked_at }));
  },

  /** Where to send the browser to approve the link at the provider. */
  async startLink(provider: Provider): Promise<string> {
    const res = await request<{ authorize_url: string }>(
      `/auth/identities/${provider}/link`,
      { method: 'POST' }
    );
    return res.authorize_url;
  },

  async unlink(provider: Provider): Promise<void> {
    await request(`/auth/identities/${provider}`, { method: 'DELETE' });
  },
};
