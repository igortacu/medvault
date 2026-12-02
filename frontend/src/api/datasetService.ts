// realDataService.ts
// Same interface as mockDataService.ts (both implement DatasetService), but
// backed by the real backend. The backend is responsible for doing exactly
// what §0 of the app schema describes: appDb endpoints hit Postgres,
// getCategoryRecords proxies live to the mock/real institutional API and
// merges it with self-uploaded documents, without ever persisting the
// institutional part.

import type {
  DatasetService,
  DataCategory,
  Institution,
  InstitutionConnection,
  MedicalRecord,
  CategoryResult,
  SourceState,
  UploadDocumentInput,
} from './types';
import type {
  CaregiverLink,
  CaregiverLinkStatus,
  CaregiverPermission,
} from './caregiver.types';
import { filterRecords } from './records';
import { ApiError, rateLimitedFrom } from './errors';

// Vite-style env access; adjust if using a different bundler (e.g. process.env for Next/CRA).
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
    if (res.status === 429) throw rateLimitedFrom(res);
    throw new ApiError(
      `Request failed: ${options.method || 'GET'} ${path} (${res.status})`,
      res.status
    );
  }
  if (res.status === 204) return null as T;
  return res.json() as Promise<T>;
}

/** An original file streamed through the backend, read as a blob. */
async function fetchOriginal(path: string): Promise<Blob> {
  const res = await fetch(`${BASE_URL}${path}`, { credentials: 'include' });
  if (!res.ok) {
    if (res.status === 429) throw rateLimitedFrom(res);
    throw new ApiError('Original file unavailable', res.status);
  }
  return res.blob();
}

// ---- Backend wire shapes (see the backend's /docs) ----

interface BackendCategoryList {
  items: BackendCategoryListItem[];
  sources: {
    institution_id: string;
    institution: string;
    status: SourceState;
    count: number;
  }[];
}

interface BackendCategoryListItem {
  id: string;
  type: string;
  title?: string | null;
  document_date?: string | null;
  specialty?: string | null;
  practitioner_name?: string | null;
  issuer_name?: string | null;
  /** "Self-uploaded", or the institution's name for institutional records. */
  source: string;
  date_added?: string | null;
  original_path: string;
  has_original?: boolean;
}

interface BackendPatientInfo {
  first_name: string | null;
  last_name: string | null;
  date_of_birth: string | null;
  weight_kg: number | null;
  height_cm: number | null;
}

export interface BackendPermissionItem {
  category: DataCategory;
  can_view: boolean;
  can_view_original: boolean;
  can_export: boolean;
  can_upload: boolean;
}

interface BackendCaregiverLinkItem {
  id: string;
  caregiver_user_id?: string | null;
  status: CaregiverLinkStatus;
  invited_at?: string | null;
  permissions: BackendPermissionItem[];
}

const SELF_UPLOADED_SOURCE = 'Self-uploaded';

/** Backend list route per category; patient_info holds measurements, not documents. */
const CATEGORY_PATHS: Partial<Record<DataCategory, string>> = {
  diagnoses: '/diagnostics',
  prescriptions: '/prescriptions',
  certificates: '/certificates',
  analyses: '/analyses',
  other_med_info: '/other-med-info',
};

export function toCaregiverPermissions(
  linkId: string,
  items: BackendPermissionItem[]
): CaregiverPermission[] {
  return items.map((p) => ({
    caregiver_link_id: linkId,
    category: p.category,
    granted: p.can_view,
  }));
}

// Institutional records only carry the institution's name, so resolve its id
// from the catalogue (fetched once) to support the institutionId filter.
let institutionsByName: Promise<Map<string, string>> | null = null;

function getInstitutionIdsByName(): Promise<Map<string, string>> {
  institutionsByName ??= request<Institution[]>('/institutions')
    .then((list) => new Map(list.map((i) => [i.name, i.id])))
    .catch(() => {
      institutionsByName = null;
      return new Map<string, string>();
    });
  return institutionsByName;
}

function toMedicalRecord(
  item: BackendCategoryListItem,
  category: DataCategory,
  institutionIds: Map<string, string>
): MedicalRecord {
  const selfUploaded = item.source === SELF_UPLOADED_SOURCE;
  // Institutional original_path: institution:{external_id}/{resourceType}/{id}
  const resourceType = selfUploaded
    ? 'DocumentReference'
    : (item.original_path.split('/')[1] ?? 'DocumentReference');
  return {
    id: item.id,
    source: selfUploaded ? 'self_uploaded' : 'institution',
    sourceLabel: item.source,
    institutionId: selfUploaded
      ? null
      : (institutionIds.get(item.source) ?? null),
    category,
    documentTypeCode: item.type,
    resourceType,
    title: item.title || item.type,
    date: item.document_date ?? item.date_added ?? null,
    originalRef: selfUploaded ? undefined : item.original_path,
    hasOriginal: item.has_original ?? selfUploaded,
  };
}

// Whose vault is listed comes from the session (see switchVault), so the
// request carries no user or patient id.
async function listCategory(category: DataCategory): Promise<CategoryResult> {
  const path = CATEGORY_PATHS[category];
  if (!path) return { records: [], sources: [] };
  const [list, institutionIds] = await Promise.all([
    request<BackendCategoryList>(path),
    getInstitutionIdsByName(),
  ]);
  return {
    records: list.items.map((item) =>
      toMedicalRecord(item, category, institutionIds)
    ),
    sources: list.sources.map((s) => ({
      institutionId: s.institution_id,
      institution: s.institution,
      status: s.status,
      count: s.count,
    })),
  };
}

const realDataService: DatasetService = {
  async logout() {
    await request<null>('/auth/logout', { method: 'POST' });
  },

  async getCurrentUser() {
    return request('/users/me');
  },

  // The backend keeps the open vault in the session; every data request then
  // reads it from there instead of taking an id.
  async switchVault(patientId) {
    await request('/caregivers/vault/switch', {
      method: 'POST',
      body: JSON.stringify({ patient_id: patientId }),
    });
  },

  // userId only labels the result: the backend answers for the open vault.
  async getPatientProfile(userId) {
    const info = await request<BackendPatientInfo>('/patient-info');
    return {
      user_id: userId,
      first_name: info.first_name ?? '',
      last_name: info.last_name ?? '',
      birth_date: info.date_of_birth ?? '',
      weight_kg: info.weight_kg ?? null,
      height_cm: info.height_cm ?? null,
    };
  },

  async updateMeasurements(_userId, update) {
    const saved = await request<{
      weight_kg: number | null;
      height_cm: number | null;
    }>('/patient-info', {
      method: 'PUT',
      body: JSON.stringify(update),
    });
    return {
      weight_kg: saved.weight_kg ?? null,
      height_cm: saved.height_cm ?? null,
    };
  },

  async getInstitutions() {
    return request('/institutions');
  },

  async getConnections() {
    return request('/institution-connections');
  },

  // No IDNP in either body: the backend uses the account's own identity.
  async connectInstitution(institutionId, consentTextVersion) {
    return request(`/institutions/${institutionId}/connect`, {
      method: 'POST',
      body: JSON.stringify({
        consent_text_version: consentTextVersion,
      }),
    });
  },

  async connectPublicInstitutions(institutionIds, consentTextVersion) {
    return request('/institutions/connect', {
      method: 'POST',
      body: JSON.stringify({
        consent_text_version: consentTextVersion,
        institution_ids: institutionIds,
      }),
    });
  },

  // The backend finishes authorization in its own OAuth callback
  // (/api/v1/institutions/callback); here we only re-read the resulting state.
  async authorizeInstitutionConnection(connectionId) {
    const connections = await request<InstitutionConnection[]>(
      '/institution-connections'
    );
    return connections.find((c) => c.id === connectionId) ?? null;
  },

  async revokeConnection(connectionId) {
    await request<null>(`/institution-connections/${connectionId}`, {
      method: 'DELETE',
    });
  },

  // GET /caregivers lists the signed-in patient's own links.
  async getCaregiverLinks(patientId): Promise<CaregiverLink[]> {
    const links = await request<BackendCaregiverLinkItem[]>('/caregivers');
    return links.map((link) => ({
      id: link.id,
      patient_id: patientId,
      caregiver_user_id: link.caregiver_user_id ?? '',
      status: link.status,
      created_at: link.invited_at ?? '',
    }));
  },

  async getCaregiverPermissions(caregiverLinkId) {
    const links = await request<BackendCaregiverLinkItem[]>('/caregivers');
    const link = links.find((l) => l.id === caregiverLinkId);
    return link ? toCaregiverPermissions(link.id, link.permissions) : [];
  },

  // No dedicated documents route: gather the self-uploaded rows from the
  // category lists.
  async getDocuments(_patientId, category: DataCategory | null = null) {
    const categories = category
      ? [category]
      : (Object.keys(CATEGORY_PATHS) as DataCategory[]);
    const lists = await Promise.all(categories.map((c) => listCategory(c)));
    return lists
      .flatMap((l) => l.records)
      .filter((r) => r.source === 'self_uploaded');
  },

  // Multipart, so no JSON Content-Type: the browser sets the boundary.
  async uploadDocument(_patientId, input: UploadDocumentInput) {
    const form = new FormData();
    form.append('file', input.file);
    form.append('category', input.category);
    form.append('document_type', input.documentTypeCode);
    if (input.title) form.append('title', input.title);
    if (input.documentDate) form.append('document_date', input.documentDate);
    const res = await fetch(`${BASE_URL}/documents/upload`, {
      method: 'POST',
      credentials: 'include',
      body: form,
    });
    if (!res.ok) {
      if (res.status === 429) throw rateLimitedFrom(res);
      throw new ApiError(`Upload failed (${res.status})`, res.status);
    }
    const uploaded: { id: string; mime_type?: string } = await res.json();
    const record: MedicalRecord = {
      id: uploaded.id,
      source: 'self_uploaded',
      sourceLabel: 'Self-uploaded',
      institutionId: null,
      category: input.category,
      documentTypeCode: input.documentTypeCode,
      resourceType: 'DocumentReference',
      title: input.title ?? input.file.name,
      date: input.documentDate ?? null,
      fileName: input.file.name,
      mimeType: uploaded.mime_type,
      hasOriginal: true,
    };
    return record;
  },

  // Backend fetches live from the institutional API for every active
  // connection, merges with self-uploaded docs, and returns one list —
  // nothing institutional is written to Postgres on this call.
  // Nothing institutional is written to Postgres on this call.
  // The backend's own filters (exact source label / date / specialty) don't
  // match MedicalRecordFilters, so filter client-side like the mock does.
  async getCategoryRecords(_patientId, category, filters) {
    const { records, sources } = await listCategory(category);
    return { records: filterRecords(records, filters), sources };
  },

  async getOriginalDocument(documentId) {
    return fetchOriginal(
      `/documents/${encodeURIComponent(documentId)}/original`
    );
  },

  async getInstitutionalOriginal(record) {
    if (!record.originalRef || !record.category) {
      throw new ApiError('No original file', 404);
    }
    const params = new URLSearchParams({
      ref: record.originalRef,
      category: record.category,
    });
    return fetchOriginal(`/documents/institutional-original?${params}`);
  },

  async getDataExports() {
    return request('/exports');
  },

  async requestExport(_patientId, exportRequest) {
    return request('/exports', {
      method: 'POST',
      body: JSON.stringify({
        categories: exportRequest.categories,
        format: exportRequest.format,
        language: exportRequest.language,
        scope_ref: exportRequest.scopeRef,
      }),
    });
  },

  // Streamed by the backend, which checks the session and the 30-minute window.
  exportFileUrl(dataExport) {
    return `${BASE_URL}${dataExport.download_url ?? ''}`;
  },
};

export default realDataService;
