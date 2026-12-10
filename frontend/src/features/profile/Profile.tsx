import { useDatasetStore } from '../../store/datasetStore.ts';
import { Card } from '../../components/Card.tsx';
import { Avatar } from '../../components/Avatar.tsx';
import { Badge } from '../../components/Badge.tsx';
import { Skeleton } from '../../components/Skeleton.tsx';
import { formatDate } from '../../utils/formatDate.ts';
import { EmptyState } from '../../components/EmptyState.tsx';
import { useState } from 'react';
import { Lock, Pencil } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { canViewCategory } from '../../lib/recipientAccess.ts';
import type { PatientProfile } from '../../api/types.ts';
import { ExportPanel } from '../exports/ExportPanel.tsx';
import { Button } from '../../components/Button.tsx';
import { MeasurementsForm } from './MeasurementsForm.tsx';
import { LinkedAccounts } from './LinkedAccounts.tsx';

const STATUS_VARIANT = {
  active: 'success',
  pending_verification: 'warning',
  locked: 'danger',
  disabled: 'danger',
} as const;

function ProfileDetails({
  profile,
  sinceLabel,
  since,
  onEdit,
  idnpMasked,
}: {
  profile: PatientProfile;
  sinceLabel: string;
  since: string;
  /** Shown only on the user's own profile. */
  onEdit?: () => void;
  /** The account's IDNP, masked by the backend; undefined hides the row. */
  idnpMasked?: string | null;
}) {
  const { t } = useTranslation('profile');
  return (
    <Card className="mt-4">
      {onEdit && (
        <div className="mb-2 flex justify-end">
          <Button variant="ghost" size="sm" onClick={onEdit}>
            <Pencil size={14} aria-hidden="true" />
            {t('edit.button')}
          </Button>
        </div>
      )}
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <div>
          <dt className="text-xs text-ink-400">{t('dateOfBirth')}</dt>
          <dd className="text-sm font-medium text-ink-900">
            {formatDate(profile.birth_date)}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-ink-400">{t('weight')}</dt>
          <dd className="text-sm font-medium text-ink-900">
            {profile.weight_kg === null
              ? t('notSet')
              : t('weightValue', { value: profile.weight_kg })}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-ink-400">{t('height')}</dt>
          <dd className="text-sm font-medium text-ink-900">
            {profile.height_cm === null
              ? t('notSet')
              : t('heightValue', { value: profile.height_cm })}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-ink-400">{sinceLabel}</dt>
          <dd className="text-sm font-medium text-ink-900">
            {formatDate(since)}
          </dd>
        </div>
        {idnpMasked !== undefined && (
          <div>
            <dt className="text-xs text-ink-400">{t('idnp')}</dt>
            <dd className="font-mono text-sm font-medium text-ink-900">
              {idnpMasked ?? t('idnpMissing')}
            </dd>
          </div>
        )}
      </dl>
      {idnpMasked !== undefined && (
        <p className="mt-4 text-xs text-ink-400">{t('idnpHint')}</p>
      )}
    </Card>
  );
}

/** Profile page while viewing a recipient's vault, gated by patient_info. */
function RecipientProfile() {
  const { t } = useTranslation(['profile', 'common']);
  const recipient = useDatasetStore((state) => state.activeRecipient);
  const profile = useDatasetStore((state) => state.recipientProfile);
  const isLoading = useDatasetStore((state) => state.isLoading);
  if (!recipient) return null;

  if (!canViewCategory(recipient, 'patient_info')) {
    return (
      <div className="px-4 py-6 sm:px-6 lg:px-10">
        <EmptyState
          icon={<Lock size={32} />}
          title={t('common:notAvailable')}
          description={t('notShared', { name: recipient.name })}
        />
      </div>
    );
  }

  return (
    <div className="px-4 py-6 sm:px-6 lg:px-10">
      <Card className="flex items-center gap-4">
        <Avatar name={recipient.name} src={recipient.photoUrl} size="lg" />
        <div>
          <p className="font-sans text-lg font-medium text-ink-900">
            {recipient.name}
          </p>
          <p className="text-sm text-ink-400">{recipient.phone}</p>
        </div>
        <Badge variant="active" className="ml-auto">
          {t('recipient')}
        </Badge>
      </Card>

      {isLoading && !profile ? (
        <Card className="mt-4 space-y-2">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-3 w-28" />
        </Card>
      ) : (
        profile && (
          <ProfileDetails
            profile={profile}
            sinceLabel={t('caregiverSince')}
            since={recipient.since}
          />
        )
      )}
    </div>
  );
}

function Profile() {
  const { t } = useTranslation('profile');
  const currentUser = useDatasetStore((state) => state.currentUser);
  const patientProfile = useDatasetStore((state) => state.patientProfile);
  const isLoading = useDatasetStore((state) => state.isLoading);
  const isViewingRecipient = useDatasetStore(
    (state) => state.activeRecipient !== null
  );
  const [isEditing, setIsEditing] = useState(false);

  if (isViewingRecipient) return <RecipientProfile />;

  if (isLoading && !currentUser) {
    return (
      <div className="px-4 py-6 sm:px-6 lg:px-10">
        <Card className="flex items-center gap-4">
          <Skeleton className="h-14 w-14 rounded-full" />
          <div className="space-y-2">
            <Skeleton className="h-4 w-40" />
            <Skeleton className="h-3 w-28" />
          </div>
        </Card>
      </div>
    );
  }

  if (!currentUser) {
    return (
      <div className="px-4 py-6 sm:px-6 lg:px-10">
        <Card>
          <p className="text-sm text-ink-400">{t('loadFailed')}</p>
        </Card>
      </div>
    );
  }

  const fullName = patientProfile
    ? `${patientProfile.first_name} ${patientProfile.last_name}`
    : currentUser.phone;

  return (
    <div className="px-4 py-6 sm:px-6 lg:px-10">
      <Card className="flex items-center gap-4">
        <Avatar name={fullName} size="lg" />
        <div>
          <p className="font-sans text-lg font-medium text-ink-900">
            {fullName}
          </p>
          <p className="text-sm text-ink-400">{currentUser.phone}</p>
        </div>
        <Badge variant={STATUS_VARIANT[currentUser.status]} className="ml-auto">
          {t(`status.${currentUser.status}`)}
        </Badge>
      </Card>

      {patientProfile &&
        (isEditing ? (
          <MeasurementsForm
            profile={patientProfile}
            onDone={() => setIsEditing(false)}
          />
        ) : (
          <ProfileDetails
            profile={patientProfile}
            sinceLabel={t('memberSince')}
            since={currentUser.created_at}
            onEdit={() => setIsEditing(true)}
            idnpMasked={currentUser.idnp_masked ?? null}
          />
        ))}

      <LinkedAccounts />

      <ExportPanel patientId={currentUser.id} />
    </div>
  );
}

export default Profile;
