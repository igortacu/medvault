import { useState } from 'react';
import { UserPlus } from 'lucide-react';
import * as Dialog from '@radix-ui/react-dialog';
import { useTranslation } from 'react-i18next';
import { Modal, ModalContent, ModalTrigger } from '../../components/Modal';
import { Button } from '../../components/Button';
import { Input } from '../../components/Input';
import { FormField } from '../../components/Formfield';
import { Checkbox } from '../../components/CheckBox';
import { useToast } from '../../components/Toast';
import { useCaregiverStore } from '../../store/caregiverStore';
import type { DataCategory } from '../../api/types';
import { ApiError } from '../../api/errors';
import { categoryLabel } from './categoryLabels';
import { GRANTABLE_CATEGORIES as CATEGORIES } from '../../api/caregiver.types';

/** Invites someone to be the signed-in patient's caregiver, by name and phone. */
export function AddCaregiverModal() {
  const { t } = useTranslation(['caregiver', 'common']);
  const inviteCaregiver = useCaregiverStore((state) => state.inviteCaregiver);
  const { showToast } = useToast();

  const [open, setOpen] = useState(false);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [phone, setPhone] = useState('');
  const [categories, setCategories] = useState<Record<DataCategory, boolean>>(
    {} as Record<DataCategory, boolean>
  );
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  function reset() {
    setFirstName('');
    setLastName('');
    setPhone('');
    setCategories({} as Record<DataCategory, boolean>);
    setError(null);
  }

  function toggleCategory(category: DataCategory) {
    setCategories((prev) => ({ ...prev, [category]: !prev[category] }));
  }

  async function handleSubmit() {
    setError(null);

    if (!firstName.trim() || !lastName.trim() || !phone.trim()) {
      setError(t('add.fillAll'));
      return;
    }

    setIsSubmitting(true);
    try {
      await inviteCaregiver({
        firstName: firstName.trim(),
        lastName: lastName.trim(),
        phone: phone.trim(),
        permissions: CATEGORIES.filter((c) => categories[c]),
      });

      showToast({
        variant: 'success',
        title: t('add.sent'),
        description: t('add.sentDescription', {
          name: `${firstName} ${lastName}`,
        }),
      });
      reset();
      setOpen(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setError(t('add.conflict'));
        return;
      }
      if (err instanceof ApiError && err.status === 422) {
        setError(t('add.fillAll'));
        return;
      }
      showToast({
        variant: 'error',
        title: t('add.failed'),
        description: t('common:pleaseTryAgain'),
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onOpenChange={(nextOpen) => {
        setOpen(nextOpen);
        if (!nextOpen) reset();
      }}
    >
      <ModalTrigger asChild>
        <Button variant="primary">
          <UserPlus size={16} />
          {t('add.button')}
        </Button>
      </ModalTrigger>
      <ModalContent title={t('add.title')} description={t('add.description')}>
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField label={t('add.firstName')} required>
              <Input
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="Ana"
              />
            </FormField>
            <FormField label={t('add.lastName')} required>
              <Input
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder="Popescu"
              />
            </FormField>
          </div>

          <FormField
            label={t('add.phone')}
            required
            hint={t('add.phoneHint')}
            error={error ?? undefined}
          >
            <Input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+373 6XXXXXXX"
            />
          </FormField>

          <div>
            <p className="font-sans text-sm font-medium text-ink-900">
              {t('add.access')}
            </p>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {CATEGORIES.map((category) => (
                <Checkbox
                  key={category}
                  id={`invite-permission-${category}`}
                  label={categoryLabel(category)}
                  checked={categories[category] ?? false}
                  onChange={() => toggleCategory(category)}
                />
              ))}
            </div>
          </div>
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <Dialog.Close asChild>
            <Button variant="ghost">{t('common:cancel')}</Button>
          </Dialog.Close>
          <Button
            variant="primary"
            isLoading={isSubmitting}
            onClick={handleSubmit}
          >
            {t('add.submit')}
          </Button>
        </div>
      </ModalContent>
    </Modal>
  );
}
