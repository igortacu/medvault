import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  externalLoginUrl,
  identityApi,
  type Provider,
} from '../../api/identityService.ts';

/** OK.ru's orange, used only for its sign-in button. */
const OK_ORANGE = '#EE8208';

export function OkMark({ size = 20 }: { size?: number }) {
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
      {providers.includes('ok') && (
        <a
          href={externalLoginUrl('ok')}
          aria-disabled={disabled}
          className={
            'flex h-11 w-full items-center justify-center gap-2 rounded-pill border border-ink-400/40 ' +
            'bg-white font-sans text-sm font-medium text-ink-900 transition-colors hover:bg-primary-50 ' +
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 ' +
            (disabled ? 'pointer-events-none opacity-50' : '')
          }
        >
          <OkMark />
          {t('external.withOk')}
        </a>
      )}
      <p className="text-center text-xs text-ink-400">{t('external.hint')}</p>
    </div>
  );
}
