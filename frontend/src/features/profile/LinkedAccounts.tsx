import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/Button.tsx';
import { Card } from '../../components/Card.tsx';
import { useToast } from '../../components/Toast.tsx';
import {
  asExternalResult,
  asProvider,
  identityApi,
  PROVIDER_NAMES,
  type LinkedIdentity,
  type Provider,
} from '../../api/identityService.ts';
import { formatDate } from '../../utils/formatDate.ts';
import { ProviderMark } from '../auth/ExternalSignIn.tsx';

/**
 * Accounts at external providers (OK.ru, Google) this account can sign in with. Linking
 * leaves for the provider's consent page; the callback brings the user back here
 * with `?oauth=<result>`, reported once as a toast.
 */
export function LinkedAccounts() {
  const { t } = useTranslation('profile');
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [linked, setLinked] = useState<LinkedIdentity[]>([]);
  const [busy, setBusy] = useState<Provider | null>(null);

  const load = useCallback(
    () => Promise.all([identityApi.providers(), identityApi.list()]),
    []
  );
  const refresh = async () => {
    const [offered, mine] = await load();
    setProviders(offered);
    setLinked(mine);
  };

  useEffect(() => {
    let alive = true;
    load()
      .then(([offered, mine]) => {
        if (!alive) return;
        setProviders(offered);
        setLinked(mine);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [load]);

  const result = asExternalResult(searchParams.get('oauth'));
  const resultProvider = asProvider(searchParams.get('provider')) ?? 'ok';
  const handled = useRef<string | null>(null);
  useEffect(() => {
    if (!result || handled.current === result) return;
    handled.current = result;
    showToast({
      variant: result === 'linked' ? 'success' : 'error',
      title: t(`linked.result.${result}`, {
        provider: PROVIDER_NAMES[resultProvider],
      }),
    });
    setSearchParams({}, { replace: true });
  }, [result, resultProvider, setSearchParams, showToast, t]);

  // Nothing to offer and nothing linked: keep the page as it was.
  if (providers.length === 0 && linked.length === 0) return null;

  async function link(provider: Provider) {
    setBusy(provider);
    try {
      window.location.assign(await identityApi.startLink(provider));
    } catch {
      setBusy(null);
      showToast({ variant: 'error', title: t('linked.linkFailed') });
    }
  }

  async function unlink(provider: Provider) {
    setBusy(provider);
    try {
      await identityApi.unlink(provider);
      await refresh();
      showToast({ variant: 'success', title: t('linked.unlinked') });
    } catch {
      showToast({ variant: 'error', title: t('linked.unlinkFailed') });
    } finally {
      setBusy(null);
    }
  }

  const rows: Provider[] = Array.from(
    new Set<Provider>([...providers, ...linked.map((l) => l.provider)])
  );

  return (
    <Card className="mt-4">
      <h2 className="font-sans text-base font-medium text-ink-900">
        {t('linked.title')}
      </h2>
      <p className="mt-1 text-sm text-ink-400">{t('linked.description')}</p>
      <ul className="mt-4 space-y-3">
        {rows.map((provider) => {
          const identity = linked.find((l) => l.provider === provider);
          return (
            <li key={provider} className="flex items-center gap-3">
              <ProviderMark provider={provider} size={28} />
              <div className="flex-1">
                <p className="text-sm font-medium text-ink-900">
                  {t(`linked.provider.${provider}`)}
                </p>
                <p className="text-xs text-ink-400">
                  {identity
                    ? t('linked.linkedOn', {
                        date: formatDate(identity.linkedAt),
                      })
                    : t('linked.notLinked')}
                </p>
              </div>
              {identity ? (
                <Button
                  variant="ghost"
                  size="sm"
                  isLoading={busy === provider}
                  onClick={() => unlink(provider)}
                >
                  {t('linked.unlink')}
                </Button>
              ) : (
                providers.includes(provider) && (
                  <Button
                    variant="outline"
                    size="sm"
                    isLoading={busy === provider}
                    onClick={() => link(provider)}
                  >
                    {t('linked.link')}
                  </Button>
                )
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
