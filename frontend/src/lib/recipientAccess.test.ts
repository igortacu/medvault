import { describe, expect, it } from 'vitest';
import { canViewCategory, firstAllowedPath } from './recipientAccess';
import type { CareRecipient } from '../api/caregiver.types';
import type { DataCategory } from '../api/types';

function recipient(granted: DataCategory[]): CareRecipient {
  return {
    linkId: 'link-1',
    patientId: 'patient-1',
    name: 'Ion Popa',
    phone: '',
    since: '',
    status: 'active',
    permissions: granted.map((category) => ({
      caregiver_link_id: 'link-1',
      category,
      granted: true,
    })),
  };
}

describe('canViewCategory', () => {
  it('lets a caregiver see the profile without a patient_info grant', () => {
    expect(canViewCategory(recipient([]), 'patient_info')).toBe(true);
  });

  it('still needs a grant for every other category', () => {
    const r = recipient(['prescriptions']);
    expect(canViewCategory(r, 'prescriptions')).toBe(true);
    expect(canViewCategory(r, 'diagnoses')).toBe(false);
  });

  it('shows everything in your own vault', () => {
    expect(canViewCategory(null, 'diagnoses')).toBe(true);
  });
});

describe('firstAllowedPath', () => {
  it('lands on the profile when nothing else is shared', () => {
    expect(firstAllowedPath(recipient([]))).toBe('/profile');
  });

  it('lands on the first shared documents tab otherwise', () => {
    expect(firstAllowedPath(recipient(['certificates']))).toBe(
      '/documents/certificates'
    );
  });
});
