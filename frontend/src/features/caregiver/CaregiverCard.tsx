import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useCaregiverStore } from '../../store/caregiverStore';
import { Card } from '../../components/Card';
import { Avatar } from '../../components/Avatar';
import { Badge } from '../../components/Badge';
import { Button } from '../../components/Button';
import { Checkbox } from '../../components/CheckBox';
import { useToast } from '../../components/Toast';
import { GRANTABLE_CATEGORIES } from '../../api/caregiver.types';
import type { Caregiver, CaregiverLinkStatus } from '../../api/caregiver.types';
import type { DataCategory } from '../../api/types';
import { categoryLabel } from './categoryLabels';

const STATUS_VARIANT: Record<
  CaregiverLinkStatus,
  'success' | 'warning' | 'danger'
> = {
  active: 'success',
  pending: 'warning',
  rejected: 'danger',
  revoked: 'danger',
};

/** One caregiver of the signed-in patient, with the categories they may see. */
export function CaregiverCard({ caregiver }: { caregiver: Caregiver }) {
  const { t } = useTranslation(['caregiver', 'common']);
  const updateCaregiverPermissions = useCaregiverStore(
    (state) => state.updateCaregiverPermissions
  );
  const { showToast } = useToast();

  const initialGranted = useMemo(() => {
    const map = {} as Record<DataCategory, boolean>;
    caregiver.permissions.forEach((permission) => {
      map[permission.category] = permission.granted;
    });
    return map;
  }, [caregiver]);

  const [granted, setGranted] =
    useState<Record<DataCategory, boolean>>(initialGranted);
  const [isSaving, setIsSaving] = useState(false);

  // Start over from the saved access whenever the store hands us a new copy
  // of this caregiver (after a save or a reload).
  const [savedGranted, setSavedGranted] = useState(initialGranted);
  if (savedGranted !== initialGranted) {
    setSavedGranted(initialGranted);
    setGranted(initialGranted);
  }

  // The backend only returns categories that have a row; a missing one is
  // simply not granted, and must still be offered so it can be granted.
  const isDirty = GRANTABLE_CATEGORIES.some(
    (category) =>
      (granted[category] ?? false) !== (initialGranted[category] ?? false)
  );

  function toggleCategory(category: DataCategory) {
    setGranted((prev) => ({ ...prev, [category]: !prev[category] }));
  }

  async function handleSave() {
    setIsSaving(true);
    try {
      await updateCaregiverPermissions({
        linkId: caregiver.linkId,
        permissions: GRANTABLE_CATEGORIES.filter(
          (category) => granted[category]
        ),
      });
      showToast({
        variant: 'success',
        title: t('detail.saved'),
        description: t('detail.savedDescription', { name: caregiver.name }),
      });
    } catch {
      showToast({
        variant: 'error',
        title: t('detail.saveFailed'),
        description: t('common:pleaseTryAgain'),
      });
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Card>
      <div className="flex items-center gap-4">
        <Avatar name={caregiver.name} size="lg" />
        <div>
          <p className="font-sans text-lg font-medium text-ink-900">
            {caregiver.name}
          </p>
          <p className="text-sm text-ink-400">{caregiver.phone}</p>
        </div>
        <Badge variant={STATUS_VARIANT[caregiver.status]} className="ml-auto">
          {t(`detail.status.${caregiver.status}`)}
        </Badge>
      </div>

      <div className="mt-6 border-t border-ink-400/20 pt-4">
        <p className="font-display text-base font-semibold text-ink-900">
          {t('detail.permissions')}
        </p>
        <p className="mt-1 text-sm text-ink-400">
          {t('detail.permissionsHint', { name: caregiver.name })}
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {GRANTABLE_CATEGORIES.map((category) => (
            <Checkbox
              key={category}
              id={`permission-${caregiver.linkId}-${category}`}
              label={categoryLabel(category)}
              checked={granted[category] ?? false}
              onChange={() => toggleCategory(category)}
            />
          ))}
        </div>

        <div className="mt-6 flex justify-end">
          <Button
            variant="primary"
            disabled={!isDirty}
            isLoading={isSaving}
            onClick={handleSave}
          >
            {t('detail.save')}
          </Button>
        </div>
      </div>
    </Card>
  );
}
