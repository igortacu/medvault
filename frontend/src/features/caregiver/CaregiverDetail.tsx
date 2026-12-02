import { useEffect } from 'react';
import { ShieldCheck } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useDatasetStore } from '../../store/datasetStore';
import { useCaregiverStore } from '../../store/caregiverStore';
import { AddCaregiverModal } from './AddCaregiverModal';
import { CaregiverCard } from './CaregiverCard';
import { Card } from '../../components/Card';
import { Skeleton } from '../../components/Skeleton';
import { EmptyState } from '../../components/EmptyState';

function CaregiverDetail() {
  const { t } = useTranslation(['caregiver', 'common']);
  const currentUser = useDatasetStore((state) => state.currentUser);
  const usersWithAccess = useCaregiverStore((state) => state.usersWithAccess);
  const isLoading = useCaregiverStore((state) => state.isLoading);
  const loadUsersWithAccess = useCaregiverStore(
    (state) => state.loadUsersWithAccess
  );

  useEffect(() => {
    if (currentUser) loadUsersWithAccess(currentUser.id);
  }, [currentUser, loadUsersWithAccess]);

  // A patient may have several caregivers; revoked links are history only.
  const caregivers = usersWithAccess.filter((c) => c.status !== 'revoked');

  return (
    <div className="px-4 py-6 sm:px-6 lg:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-xl font-semibold text-ink-900">
            {t('detail.title')}
          </h1>
          <p className="mt-1 text-sm text-ink-400">{t('detail.subtitle')}</p>
        </div>
        {currentUser && caregivers.length > 0 && <AddCaregiverModal />}
      </div>

      <div className="mt-6 space-y-4">
        {isLoading && usersWithAccess.length === 0 && (
          <Card className="flex items-center gap-4">
            <Skeleton className="h-14 w-14 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-3 w-28" />
            </div>
          </Card>
        )}

        {!isLoading && caregivers.length === 0 && (
          <EmptyState
            icon={<ShieldCheck size={32} />}
            title={t('detail.emptyTitle')}
            description={t('detail.emptyDescription')}
            action={currentUser && <AddCaregiverModal />}
          />
        )}

        {caregivers.map((caregiver) => (
          <CaregiverCard key={caregiver.linkId} caregiver={caregiver} />
        ))}
      </div>
    </div>
  );
}

export default CaregiverDetail;
