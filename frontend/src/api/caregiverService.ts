// caregiverService.ts
// Same interface as mockCaregiverService.ts (both implement CaregiverService),
// but backed by the real backend.

import { GRANTABLE_CATEGORIES } from './caregiver.types';
import type {
  CareRecipient,
  Caregiver,
  CaregiverLinkStatus,
  CaregiverService,
} from './caregiver.types';
import type { DataCategory } from './types';
import { toCaregiverPermissions } from './datasetService';
import type { BackendPermissionItem } from './datasetService';
import { ApiError } from './errors';

const BASE_URL: string =
  (import.meta as unknown as { env?: Record<string, string> }).env
    ?.VITE_API_BASE_URL || '/api/v1';

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    ...options,
  });
  if (!res.ok) {
    throw new ApiError(
      `Request failed: ${options.method || 'GET'} ${path} (${res.status})`,
      res.status
    );
  }
  if (res.status === 204) return null as T;
  return res.json() as Promise<T>;
}

// ---- Backend wire shapes (see the backend's /docs) ----

interface BackendCaregiverLinkItem {
  id: string;
  caregiver_user_id?: string | null;
  first_name: string;
  last_name: string;
  phone: string;
  status: CaregiverLinkStatus;
  permissions: BackendPermissionItem[];
}

interface BackendCaredPatientItem {
  link_id: string;
  patient_user_id: string;
  status: CaregiverLinkStatus;
  since?: string | null;
  permissions: BackendPermissionItem[];
  first_name?: string | null;
  last_name?: string | null;
  date_of_birth?: string | null;
}

function toCaregiver(link: BackendCaregiverLinkItem): Caregiver {
  return {
    linkId: link.id,
    userId: link.caregiver_user_id ?? '',
    name: `${link.first_name} ${link.last_name}`.trim(),
    phone: link.phone,
    status: link.status,
    permissions: toCaregiverPermissions(link.id, link.permissions),
  };
}

async function getCaregiver(linkId: string): Promise<Caregiver> {
  const links = await request<BackendCaregiverLinkItem[]>('/caregivers');
  const link = links.find((l) => l.id === linkId);
  if (!link) throw new Error(`Caregiver link ${linkId} not found`);
  return toCaregiver(link);
}

// /caregivers/patients carries each patient's name and birth date (every
// active caregiver may see them, see migration 0016). The phone isn't exposed.
function toCareRecipient(item: BackendCaredPatientItem): CareRecipient {
  return {
    linkId: item.link_id,
    patientId: item.patient_user_id,
    name: `${item.first_name ?? ''} ${item.last_name ?? ''}`.trim(),
    phone: '',
    birthDate: item.date_of_birth ?? undefined,
    since: item.since ?? '',
    status: item.status,
    permissions: toCaregiverPermissions(item.link_id, item.permissions),
  };
}

// Invites addressed to my phone (GET /caregivers/invites, migration 0015):
// not links of mine yet, so /caregivers/patients cannot list them.
interface BackendPendingInvite {
  link_id: string;
  patient_user_id: string;
  patient_first_name: string;
  patient_last_name: string;
  invited_at?: string | null;
  categories: DataCategory[];
}

function toPendingRecipient(invite: BackendPendingInvite): CareRecipient {
  return {
    linkId: invite.link_id,
    patientId: invite.patient_user_id,
    name: `${invite.patient_first_name} ${invite.patient_last_name}`.trim(),
    phone: '',
    since: invite.invited_at ?? '',
    status: 'pending',
    permissions: toCaregiverPermissions(
      invite.link_id,
      invite.categories.map((category) => ({
        category,
        can_view: true,
        can_view_original: false,
        can_export: false,
        can_upload: false,
      }))
    ),
  };
}

const caregiverService: CaregiverService = {
  // Both lists are scoped to the signed-in user by the backend, so the
  // id arguments are ignored.
  async getUsersWithAccess() {
    const links = await request<BackendCaregiverLinkItem[]>('/caregivers');
    return links.map(toCaregiver);
  },

  // People I care for (active) plus the invites still waiting for my answer.
  async getUsersICareFor() {
    const [items, invites] = await Promise.all([
      request<BackendCaredPatientItem[]>('/caregivers/patients'),
      request<BackendPendingInvite[]>('/caregivers/invites'),
    ]);
    return [...invites.map(toPendingRecipient), ...items.map(toCareRecipient)];
  },

  // The invite names the person; what they may see is set on the new link.
  async inviteCaregiver(request_) {
    const link = await request<{ id: string }>('/caregivers/invite', {
      method: 'POST',
      body: JSON.stringify({
        first_name: request_.firstName,
        last_name: request_.lastName,
        phone: request_.phone,
      }),
    });
    if (request_.permissions.length > 0) {
      await caregiverService.updateCaregiverPermissions({
        linkId: link.id,
        permissions: request_.permissions,
      });
    }
    return getCaregiver(link.id);
  },

  // The UI grants view access per category; send every grantable category so
  // the unchecked ones are revoked. patient_info is left alone: viewing it is
  // implicit, and its row only carries the right to record measurements.
  async updateCaregiverPermissions(request_) {
    await request(`/caregivers/links/${request_.linkId}/permissions`, {
      method: 'PUT',
      body: JSON.stringify({
        permissions: GRANTABLE_CATEGORIES.map((category) => ({
          category,
          can_view: request_.permissions.includes(category),
        })),
      }),
    });
    return getCaregiver(request_.linkId);
  },

  async respondToCaregiverRequest(request_) {
    const action = request_.accept ? 'accept' : 'reject';
    const result = await request<{ id: string; status: CaregiverLinkStatus }>(
      `/caregivers/links/${request_.linkId}/${action}`,
      { method: 'POST' }
    );
    // Only active links come back from /caregivers/patients.
    const items = await request<BackendCaredPatientItem[]>(
      '/caregivers/patients'
    );
    const item = items.find((i) => i.link_id === request_.linkId);
    if (item) return toCareRecipient(item);
    return {
      linkId: result.id,
      patientId: '',
      name: '',
      phone: '',
      since: '',
      status: result.status,
      permissions: [],
    };
  },

  async revokeCaregiverLink(linkId) {
    await request(`/caregivers/links/${linkId}/revoke`, { method: 'POST' });
  },
};

export default caregiverService;
