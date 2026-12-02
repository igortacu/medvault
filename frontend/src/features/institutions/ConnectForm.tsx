import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { IdCard, ShieldCheck } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/Button';
import { Checkbox } from '../../components/CheckBox';
import { CooldownNotice } from '../../components/CooldownNotice';
import type { Institution } from '../../api/types';
import { CONSENT_POINTS } from './consent';

export interface ConnectFormProps {
  /** The institutions this consent covers, listed for the patient to read. */
  institutions: Institution[];
  /** Let the patient untick institutions; all start ticked. */
  selectable?: boolean;
  submitLabel: string;
  isSubmitting?: boolean;
  /** Seconds left on a rate-limit cooldown; submitting waits until it ends. */
  cooldownSeconds?: number;
  /** Shown above the institution list, e.g. a picker for "Add institution". */
  children?: ReactNode;
  /** Extra buttons next to submit (e.g. Cancel in a modal). */
  secondaryAction?: ReactNode;
  /** Receives the institutions the consent was given for. */
  onSubmit: (institutionIds: string[]) => void;
}

/**
 * One consent screen. There is no IDNP field: the backend identifies the
 * patient to each institution with the IDNP, name and date of birth stored on
 * the account, so nobody can connect with someone else's IDNP.
 */
export function ConnectForm({
  institutions,
  selectable,
  submitLabel,
  isSubmitting,
  cooldownSeconds = 0,
  children,
  secondaryAction,
  onSubmit,
}: ConnectFormProps) {
  const { t } = useTranslation('institutions');
  const consentId = useId();
  const listId = useId();
  const [consented, setConsented] = useState(false);
  const [consentError, setConsentError] = useState(false);
  // Track the unticked ones, so an institution that appears later starts
  // ticked like the rest.
  const [unticked, setUnticked] = useState<Set<string>>(() => new Set());
  const [selectionError, setSelectionError] = useState(false);

  const chosen = selectable
    ? institutions.filter((i) => !unticked.has(i.id))
    : institutions;
  const allChosen = chosen.length === institutions.length;

  function toggle(institutionId: string) {
    setSelectionError(false);
    setUnticked((previous) => {
      const next = new Set(previous);
      if (next.has(institutionId)) next.delete(institutionId);
      else next.add(institutionId);
      return next;
    });
  }

  function toggleAll() {
    setSelectionError(false);
    setUnticked(allChosen ? new Set(institutions.map((i) => i.id)) : new Set());
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setConsentError(!consented);
    setSelectionError(institutions.length > 0 && chosen.length === 0);
    if (!consented || chosen.length === 0) return;
    onSubmit(chosen.map((i) => i.id));
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      <p className="flex items-start gap-2 text-sm text-ink-600">
        <IdCard
          size={16}
          className="mt-0.5 shrink-0 text-primary-600"
          aria-hidden
        />
        {t('form.identityNote')}
      </p>

      {children}

      {institutions.length > 0 && (
        <div className="rounded-xl border border-ink-400/20 bg-primary-50/40 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-2 font-sans text-sm font-medium text-ink-900">
              <ShieldCheck size={16} className="text-primary-600" aria-hidden />
              {chosen.length === 0
                ? t('form.choose')
                : chosen.length === 1
                  ? t('form.connectingToOne', { name: chosen[0].name })
                  : t('form.connectingTo', { count: chosen.length })}
            </p>
            {selectable && institutions.length > 1 && (
              <button
                type="button"
                onClick={toggleAll}
                className="rounded-md text-sm font-medium text-primary-600 hover:text-primary-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500"
              >
                {allChosen ? t('form.clearAll') : t('form.selectAll')}
              </button>
            )}
          </div>

          {selectable ? (
            <fieldset className="mt-3">
              <legend className="sr-only">{t('form.listLegend')}</legend>
              <div className="grid grid-cols-1 gap-x-4 gap-y-2 sm:grid-cols-2">
                {institutions.map((institution) => (
                  <Checkbox
                    key={institution.id}
                    id={`${listId}-${institution.id}`}
                    checked={!unticked.has(institution.id)}
                    onChange={() => toggle(institution.id)}
                    label={
                      institution.city
                        ? `${institution.name} · ${institution.city}`
                        : institution.name
                    }
                  />
                ))}
              </div>
              {selectionError && (
                <p className="mt-2 text-sm text-coral-500">
                  {t('form.chooseOne')}
                </p>
              )}
            </fieldset>
          ) : (
            institutions.length > 1 && (
              <ul className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 text-sm text-ink-600 sm:grid-cols-2">
                {institutions.map((institution) => (
                  <li key={institution.id}>
                    {institution.name}
                    {institution.city && (
                      <span className="text-ink-400">
                        {' '}
                        · {institution.city}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )
          )}

          <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink-600">
            {CONSENT_POINTS.map((point) => (
              <li key={point}>{t(`consent.${point}`)}</li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <Checkbox
          id={consentId}
          invalid={consentError}
          checked={consented}
          onChange={(e) => {
            setConsented(e.target.checked);
            if (e.target.checked) setConsentError(false);
          }}
          label={chosen.length === 1 ? t('form.agreeOne') : t('form.agreeMany')}
        />
        {consentError && (
          <p className="mt-1 text-sm text-coral-500">
            {t('form.consentRequired')}
          </p>
        )}
      </div>

      <CooldownNotice seconds={cooldownSeconds} className="text-right" />

      <div className="flex flex-wrap justify-end gap-3">
        {secondaryAction}
        <Button
          type="submit"
          isLoading={isSubmitting}
          disabled={institutions.length === 0 || cooldownSeconds > 0}
        >
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
