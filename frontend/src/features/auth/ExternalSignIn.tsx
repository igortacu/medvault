import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  externalLoginUrl,
  identityApi,
  type Provider,
} from '../../api/identityService.ts';

/** OK.ru's orange, used only for its sign-in button. */
const OK_ORANGE = '#EE8208';

function OkMark({ size = 20 }: { size?: number }) {
  return (
    <span
      aria-hidden="true"
      className="inline-flex items-center justify-center rounded-full font-sans text-[11px] font-bold lowercase text-white"
      style={{ width: size, height: size, backgroundColor: OK_ORANGE }}
    >
      ok
    </span>
  );
}

/** Google's four-colour "G", as its sign-in branding asks for. */
function GoogleMark({ size = 20 }: { size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 48 48">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

/** A provider's logo, for its button and its row on the profile page. */
export function ProviderMark({
  provider,
  size = 20,
}: {
  provider: Provider;
  size?: number;
}) {
  return provider === 'google' ? (
    <GoogleMark size={size} />
  ) : (
    <OkMark size={size} />
  );
}

const BUTTON_LABEL = {
  ok: 'external.withOk',
  google: 'external.withGoogle',
} as const satisfies Record<Provider, string>;

/**
 * "or" divider plus one button per provider the backend offers. Renders nothing
 * when external sign-in is off (or the backend can't be reached).
 */
export function ExternalSignIn({ disabled }: { disabled?: boolean }) {
  const { t } = useTranslation('auth');
  const [providers, setProviders] = useState<Provider[]>([]);

  useEffect(() => {
    let alive = true;
    identityApi
      .providers()
      .then((list) => alive && setProviders(list))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  if (providers.length === 0) return null;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 text-xs text-ink-400">
        <span className="h-px flex-1 bg-ink-400/30" />
        {t('external.or')}
        <span className="h-px flex-1 bg-ink-400/30" />
      </div>
      {providers.map((provider) => (
        <a
          key={provider}
          href={externalLoginUrl(provider)}
          aria-disabled={disabled}
          className={
            'flex h-11 w-full items-center justify-center gap-2 rounded-pill border border-ink-400/40 ' +
            'bg-white font-sans text-sm font-medium text-ink-900 transition-colors hover:bg-primary-50 ' +
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 ' +
            (disabled ? 'pointer-events-none opacity-50' : '')
          }
        >
          <ProviderMark provider={provider} />
          {t(BUTTON_LABEL[provider])}
        </a>
      ))}
      <p className="text-center text-xs text-ink-400">{t('external.hint')}</p>
    </div>
  );
}
