import { useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { IdCard, Mail, Phone } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import {
  authApi,
  FieldErrors,
  RateLimited,
  type Challenge,
} from '../../api/authService.ts';
import { ApiError } from '../../api/errors.ts';
import {
  identityApi,
  PROVIDER_NAMES,
  readSignupReturn,
} from '../../api/identityService.ts';
import i18n from '../../i18n';
import { Button } from '../../components/Button.tsx';
import { FormField } from '../../components/Formfield.tsx';
import { Input } from '../../components/Input.tsx';
import { useDatasetStore } from '../../store/datasetStore.ts';
import { AuthLayout } from './AuthLayout.tsx';
import { CodeStep } from './CodeStep.tsx';
import { ProviderMark } from './ExternalSignIn.tsx';
import { PasswordInput } from './PasswordInput.tsx';
import { PasswordStrength } from './PasswordStrength.tsx';
import { passwordChecks } from './passwordRules.ts';
import {
  cleanIdnpInput,
  IDNP_LENGTH,
  isoDate,
  normalizeEmail,
  normalizeIdnp,
  normalizePhone,
  validateConfirm,
  validateDob,
  validateEmail,
  validateIdnp,
  validateName,
  validatePhone,
} from './signupRules.ts';

// In form order, so a failed submit can focus the first invalid field.
const FIELDS = [
  'first_name',
  'last_name',
  'phone',
  'email',
  'date_of_birth',
  'idnp',
  'password',
  'confirm_password',
] as const;
type FieldName = (typeof FIELDS)[number];
type Form = Record<FieldName, string>;

function validate(form: Form): Partial<Record<FieldName, string>> {
  const errors: Partial<Record<FieldName, string | null>> = {
    first_name: validateName(form.first_name),
    last_name: validateName(form.last_name),
    phone: validatePhone(form.phone),
    email: validateEmail(form.email),
    date_of_birth: validateDob(form.date_of_birth),
    idnp: validateIdnp(form.idnp),
    password: passwordChecks(form.password).every((c) => c.ok)
      ? null
      : i18n.t('auth:signup.passwordIncomplete'),
    confirm_password: validateConfirm(form.password, form.confirm_password),
  };
  return Object.fromEntries(
    Object.entries(errors).filter(([, message]) => message)
  ) as Partial<Record<FieldName, string>>;
}

type ExternalStatus = 'none' | 'loading' | 'ready' | 'expired';

function Signup() {
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useTranslation('auth');
  // Back from OK or Google with an account there that has no MedVault account
  // yet: the fragment holds a pending sign-up token and the provider. Read once;
  // the effect below clears the URL.
  const [fromProvider] = useState(() => readSignupReturn(location.hash));
  const provider = fromProvider.provider ?? 'ok';
  const providerName = { provider: PROVIDER_NAMES[provider] };
  const [externalToken, setExternalToken] = useState(fromProvider.token);
  const [externalStatus, setExternalStatus] = useState<ExternalStatus>(() =>
    externalToken ? 'loading' : 'none'
  );
  const [form, setForm] = useState<Form>({
    first_name: '',
    last_name: '',
    phone: '+373',
    email: '',
    date_of_birth: '',
    idnp: '',
    password: '',
    confirm_password: '',
  });
  const [touched, setTouched] = useState<Partial<Record<FieldName, boolean>>>(
    {}
  );
  const [submitted, setSubmitted] = useState(false);
  const [serverErrors, setServerErrors] = useState<
    Partial<Record<FieldName, string>>
  >({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [challenge, setChallenge] = useState<Challenge | null>(null);

  useEffect(() => {
    if (location.hash) navigate('/signup', { replace: true });
  }, [location.hash, navigate]);

  // Pre-fill what the provider shared; anything the user already typed wins.
  useEffect(() => {
    if (!externalToken) return;
    let alive = true;
    identityApi
      .pendingSignup(externalToken)
      .then((prefill) => {
        if (!alive) return;
        if (!prefill) {
          setExternalToken(null);
          setExternalStatus('expired');
          return;
        }
        setForm((f) => ({
          ...f,
          first_name: f.first_name || prefill.firstName || '',
          last_name: f.last_name || prefill.lastName || '',
          date_of_birth: f.date_of_birth || prefill.dateOfBirth || '',
        }));
        setExternalStatus('ready');
      })
      .catch(() => alive && setExternalStatus('ready'));
    return () => {
      alive = false;
    };
  }, [externalToken]);

  const clientErrors = validate(form);
  // A backend message wins until the user edits that field; client checks show
  // once a field has been left or a submit was attempted.
  const errorFor = (name: FieldName) =>
    serverErrors[name] ??
    (touched[name] || submitted ? clientErrors[name] : undefined);

  const bind = (name: FieldName) => ({
    name,
    value: form[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setServerErrors((e) => ({ ...e, [name]: undefined }));
    },
    onBlur: () => setTouched((t) => ({ ...t, [name]: true })),
  });

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitted(true);
    setFormError(null);

    const firstInvalid = FIELDS.find((f) => clientErrors[f]);
    if (firstInvalid) {
      event.currentTarget
        .querySelector<HTMLInputElement>(`[name="${firstInvalid}"]`)
        ?.focus();
      return;
    }

    setIsSubmitting(true);
    try {
      const result = await authApi.signup({
        firstName: form.first_name.trim(),
        lastName: form.last_name.trim(),
        phone: normalizePhone(form.phone)!,
        email: normalizeEmail(form.email)!,
        dateOfBirth: form.date_of_birth,
        idnp: normalizeIdnp(form.idnp),
        password: form.password,
        externalSignup: externalToken ?? undefined,
      });
      if (result.user) {
        // Started with a provider: signed in already, no code to enter.
        useDatasetStore.setState({ needsLogin: false });
        navigate('/profile', { replace: true });
        return;
      }
      setChallenge(result.challenge);
    } catch (err) {
      if (err instanceof FieldErrors && err.errors.external_signup) {
        // The provider hand-off expired: the form can still be sent without it.
        setExternalToken(null);
        setExternalStatus('expired');
      } else if (err instanceof FieldErrors) {
        setServerErrors(err.errors as Partial<Record<FieldName, string>>);
      } else if (err instanceof RateLimited) {
        setFormError(t('error.tooManyAttempts'));
      } else if (err instanceof ApiError && err.status === 409) {
        // Only a sign-up started with a provider says plainly that the details
        // are taken.
        setFormError(
          externalToken
            ? t('signup.external.taken', providerName)
            : t('signup.conflict')
        );
      } else {
        setFormError(t('signup.failed'));
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (challenge) {
    return (
      <AuthLayout subtitle={t('signup.verifySubtitle')}>
        <CodeStep
          challenge={challenge}
          onChallenge={setChallenge}
          onRestart={() => setChallenge(null)}
          onVerify={async (code) => {
            await authApi.verifySignup(challenge.challengeId, code);
            // The redirect that brought us here set this; sign-in is what clears it.
            useDatasetStore.setState({ needsLogin: false });
            navigate('/profile', { replace: true });
          }}
        />
      </AuthLayout>
    );
  }

  return (
    <AuthLayout subtitle={t('signup.subtitle')}>
      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        {externalStatus === 'ready' && (
          <div className="flex gap-3 rounded-card bg-primary-50 p-4 text-sm text-ink-600">
            <ProviderMark provider={provider} size={24} />
            <div className="space-y-1">
              <p className="font-medium text-ink-900">
                {t('signup.external.title', providerName)}
              </p>
              <p>{t('signup.external.text', providerName)}</p>
              <p className="text-xs text-ink-400">
                {t('signup.external.haveAccount', providerName)}
              </p>
            </div>
          </div>
        )}
        {externalStatus === 'expired' && (
          <p role="alert" className="text-sm text-coral-500">
            {t('signup.external.expired', providerName)}
          </p>
        )}
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 sm:gap-3">
          <FormField
            label={t('field.firstName')}
            error={errorFor('first_name')}
            required
          >
            <Input autoComplete="given-name" {...bind('first_name')} />
          </FormField>
          <FormField
            label={t('field.surname')}
            error={errorFor('last_name')}
            required
          >
            <Input autoComplete="family-name" {...bind('last_name')} />
          </FormField>
        </div>

        <FormField
          label={t('field.phone')}
          error={errorFor('phone')}
          hint={t('signup.phoneHint')}
          required
        >
          <Input
            type="tel"
            autoComplete="tel"
            inputMode="tel"
            placeholder="+37369000000"
            leftIcon={<Phone size={16} />}
            {...bind('phone')}
          />
        </FormField>

        <FormField
          label={t('field.email')}
          error={errorFor('email')}
          hint={
            externalToken
              ? t('signup.external.emailHint', providerName)
              : t('signup.emailHint')
          }
          required
        >
          <Input
            type="email"
            autoComplete="email"
            inputMode="email"
            placeholder="name@example.com"
            leftIcon={<Mail size={16} />}
            {...bind('email')}
          />
        </FormField>

        <FormField
          label={t('field.dateOfBirth')}
          error={errorFor('date_of_birth')}
          required
        >
          <Input
            type="date"
            autoComplete="bday"
            max={isoDate(new Date())}
            {...bind('date_of_birth')}
          />
        </FormField>

        <FormField
          label={t('field.idnp')}
          error={errorFor('idnp')}
          hint={t('signup.idnpHint')}
          required
        >
          <Input
            inputMode="numeric"
            autoComplete="off"
            placeholder="2001234567891"
            leftIcon={<IdCard size={16} />}
            rightIcon={
              <span
                aria-hidden="true"
                className={`text-xs tabular-nums ${form.idnp.length === IDNP_LENGTH ? 'text-primary-600' : ''}`}
              >
                {form.idnp.length}/{IDNP_LENGTH}
              </span>
            }
            {...bind('idnp')}
            onPaste={(e) => {
              // A pasted number longer than an IDNP is refused, never cut to 13
              // digits: a truncated number could be someone else's IDNP.
              const pasted = e.clipboardData
                .getData('text')
                .replace(/[\s.-]+/g, '');
              if (pasted.length > IDNP_LENGTH) {
                e.preventDefault();
                setTouched((t) => ({ ...t, idnp: true }));
                setServerErrors((errors) => ({
                  ...errors,
                  idnp: validateIdnp(pasted) ?? undefined,
                }));
              }
            }}
            onChange={(e) => {
              const idnp = cleanIdnpInput(e.target.value);
              setForm((f) => ({ ...f, idnp }));
              setServerErrors((errors) => ({ ...errors, idnp: undefined }));
            }}
          />
        </FormField>

        <div className="space-y-2">
          <FormField
            label={t('field.password')}
            error={errorFor('password')}
            required
          >
            <PasswordInput autoComplete="new-password" {...bind('password')} />
          </FormField>
          <PasswordStrength password={form.password} />
        </div>

        <FormField
          label={t('field.confirmPassword')}
          error={errorFor('confirm_password')}
          required
        >
          <PasswordInput
            autoComplete="new-password"
            {...bind('confirm_password')}
          />
        </FormField>

        {formError && (
          <p role="alert" className="text-sm text-coral-500">
            {formError}
          </p>
        )}

        <Button type="submit" className="w-full" isLoading={isSubmitting}>
          {t('createAccount')}
        </Button>

        <p className="text-center text-sm text-ink-600">
          {t('signup.haveAccount')}{' '}
          <Link to="/login" className="text-primary-600 hover:underline">
            {t('signIn')}
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}

export default Signup;
