import { describe, expect, it } from 'vitest';
import {
  asExternalResult,
  readLoginReturn,
  readSignupReturn,
} from './identityService';

describe('readLoginReturn', () => {
  it('reads the challenge the OK callback left in the fragment', () => {
    const back = readLoginReturn(
      '#challenge=abc_DEF-123&sent_to=m%2A%2A%2A%40e%2A%2A%2A.com'
    );
    expect(back.challenge).toEqual({
      challengeId: 'abc_DEF-123',
      expiresIn: 300,
      sentTo: 'm***@e***.com',
    });
    expect(back.result).toBeNull();
    expect(back.provider).toBeNull();
  });

  it('reads a known result word and ignores unknown ones', () => {
    expect(readLoginReturn('#oauth=not_linked&provider=google')).toEqual({
      challenge: null,
      result: 'not_linked',
      provider: 'google',
    });
    expect(
      readLoginReturn('#oauth=error&provider=facebook').provider
    ).toBeNull();
    expect(readLoginReturn('#oauth=<script>').result).toBeNull();
    expect(readLoginReturn('').challenge).toBeNull();
  });

  it('only accepts the documented result words', () => {
    expect(asExternalResult('linked')).toBe('linked');
    expect(asExternalResult('constructor')).toBeNull();
    expect(asExternalResult(null)).toBeNull();
  });
});

describe('readSignupReturn', () => {
  it('reads the pending token and its provider', () => {
    const token = 'A'.repeat(43);
    expect(readSignupReturn(`#oauth_signup=${token}&provider=google`)).toEqual({
      token,
      provider: 'google',
    });
    expect(readSignupReturn('#oauth_signup=../x&provider=ok')).toEqual({
      token: null,
      provider: 'ok',
    });
  });
});
