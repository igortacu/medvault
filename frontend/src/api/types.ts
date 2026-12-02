// types.ts
// Shared types for both mockDataService.ts and realDataService.ts, so the
// two stay interchangeable at the type level, not just by convention.

import type { CaregiverLink, CaregiverPermission } from './caregiver.types';

export type DataCategory =
  | 'diagnoses'
  | 'certificates'
  | 'analyses'
  | 'prescriptions'
  | 'patient_info'
  | 'other_med_info';

export type UserStatus =
  'pending_verification' | 'active' | 'locked' | 'disabled';
export type InstitutionType = 'public' | 'private';
export type ConnectionOrigin = 'auto_public' | 'user_added';
export type ConnectionStatus =
  | 'pending_consent'
  | 'authorizing'
  | 'active'
  | 'no_match'
  | 'revoked'
  | 'expired'
  | 'error';
export type CaregiverLinkStatus = 'pending' | 'active' | 'rejected' | 'revoked';
export type DocumentStatus = 'stored' | 'rejected';
export type ExportStatus =
  'requested' | 'processing' | 'ready' | 'failed' | 'expired';
export type ExportFormat = 'pdf' | 'json';

export interface DocumentTypeDef {
  code: string;
  category: DataCategory;
  label: string;
}

export interface User {
  id: string;
  phone: string;
  email: string;
  status: UserStatus;
  created_at: string;
  /** e.g. "200•••••••891"; the full IDNP never reaches the browser. */
  idnp_masked?: string | null;
}

export interface PatientProfile {
  user_id: string;
  first_name: string;
  last_name: string;
  birth_date: string;
  /** null until the patient (or a caregiver) enters a measurement. */
  weight_kg: number | null;
  height_cm: number | null;
}

export interface MeasurementUpdate {
  weight_kg?: number;
  height_cm?: number;
}

/**
 * Seed-only profile row. The mock keeps the IDNP here solely to play the
 * institution's side (matching the FHIR Patient on connect); MedVault itself
 * never stores or shows it, so it never leaves the mock service.
 */
export interface SeedPatientProfile extends PatientProfile {
  idnp: string;
}

export interface Institution {
  id: string;
  external_id?: string;
  name: string;
  type: InstitutionType;
  city: string | null;
}

export interface InstitutionConnection {
  id: string;
  patient_id?: string;
  institution_id: string;
  origin: ConnectionOrigin;
  status: ConnectionStatus;
  connected_at: string | null;
  revoked_at?: string | null;
  granted_scopes?: string[] | null;
  /** Why an error/no_match/expired connection ended up that way. */
  failure_reason?: string | null;
  consented_at?: string | null;
  last_fetched_at?: string | null;
  created_at?: string;
}

/** Response of POST /api/v1/institutions/{id}/connect — the browser is then sent
 * to authorize_url to finish the institution's OAuth flow. */
export interface ConnectInstitutionResponse {
  connection_id: string;
  authorize_url: string;
}

/** Response of POST /api/v1/institutions/connect (every public institution under
 * one consent). authorize_url is null when there was nothing to authorize. */
export interface ConnectPublicInstitutionsResponse {
  authorize_url: string | null;
  connections: {
    connection_id: string;
    institution_id: string;
    status: ConnectionStatus;
  }[];
}

export interface SelfUploadedDocument {
  id: string;
  patient_id: string;
  document_type_code: string;
  title: string;
  file_name: string;
  mime_type: string;
  file_url: string;
  status: DocumentStatus;
  uploaded_at: string;
}

/** Mirrors the backend's ExportResponse (GET/POST /patients/{id}/exports). */
export interface DataExport {
  id: string;
  categories: DataCategory[];
  status: ExportStatus;
  format: ExportFormat;
  single_record: boolean;
  created_at: string;
  completed_at: string | null;
  /** End of the 30-minute download window once ready. */
  expires_at: string | null;
  /** Set only while the file can be downloaded. */
  download_url: string | null;
}

export interface ExportRequest {
  categories: DataCategory[];
  format: ExportFormat;
  /** Language of the PDF's headings and labels. */
  language: string;
  /** One record only: 'document:<uuid>' or an institutional record reference. */
  scopeRef?: string;
}

export interface AuditLog {
  id: string;
  actor_user_id: string;
  action: string;
  target: string;
  created_at: string;
}

/** A raw FHIR-ish resource as stored/returned by the mock institutional API. */
export interface FhirResource {
  resourceType: string;
  id: string;
  meta?: { source?: string };
  category?: { coding: { system: string; code: string }[] };
  code?: { text?: string };
  medicationCodeableConcept?: { text?: string };
  effectiveDateTime?: string;
  recordedDate?: string;
  authoredOn?: string;
  period?: { start?: string; end?: string };
  [key: string]: unknown;
}

export type InstitutionCollections = Record<string, FhirResource[]>;

export interface SeedData {
  appDb: {
    document_types: DocumentTypeDef[];
    users: User[];
    patient_profiles: SeedPatientProfile[];
    institutions: Institution[];
    institution_connections: InstitutionConnection[];
    caregiver_links: CaregiverLink[];
    caregiver_permissions: CaregiverPermission[];
    documents: SelfUploadedDocument[];
    data_exports: DataExport[];
    audit_logs: AuditLog[];
  };
  institutionalData: Record<string, InstitutionCollections>;
}

/** Unified shape returned to the UI, regardless of where a record came from. */
export interface MedicalRecord {
  id: string;
  source: 'self_uploaded' | 'institution';
  sourceLabel: string;
  institutionId: string | null;
  category: DataCategory | null;
  documentTypeCode: string | null;
  /**
   * The FHIR resource type ('DocumentReference' for self-uploads). The UI
   * labels it as the record's kind, since DataCategory alone is too coarse
   * (e.g. 'analyses' covers both a lab Observation and an imaging report).
   */
  resourceType: string;
  title: string;
  date: string | null;
  fileName?: string;
  mimeType?: string;
  status?: DocumentStatus;
  raw?: FhirResource;
  /** Institutional rows: the record reference the original is fetched by. */
  originalRef?: string;
  /** Whether there is an original file to open (self-uploads always). */
  hasOriginal?: boolean;
}

/** How one connected institution answered a live category fetch. */
export type SourceState =
  'ok' | 'timeout' | 'unauthorised' | 'unavailable' | 'needs_reconnect';

export interface SourceStatus {
  institutionId: string;
  institution: string;
  status: SourceState;
  count: number;
}

export interface CategoryResult {
  records: MedicalRecord[];
  /** One entry per active connection consulted (empty without connections). */
  sources: SourceStatus[];
}

/** Multipart fields of POST /documents/upload (into the vault open in the session). */
export interface UploadDocumentInput {
  file: File;
  category: DataCategory;
  documentTypeCode: string;
  title?: string;
  documentDate?: string; // YYYY-MM-DD
}
export interface MedicalRecordFilters {
  search?: string;
  documentTypeCode?: string;
  institutionId?: string;
  source?: 'self_uploaded' | 'institution';
  dateFrom?: string;
  dateTo?: string;
}

/** The interface both mockDataService and realDataService implement. */
export interface DatasetService {
  logout(): Promise<void>;
  getCurrentUser(): Promise<User>;
  /** Opens a recipient's vault in the session (null: back to the user's own).
   * Data requests then carry no id: the backend reads the vault from the session. */
  switchVault(patientId: string | null): Promise<void>;
  getPatientProfile(userId: string): Promise<PatientProfile | null>;
  /** Saves the patient's own weight and/or height; omitted fields keep their value. */
  updateMeasurements(
    userId: string,
    update: MeasurementUpdate
  ): Promise<Pick<PatientProfile, 'weight_kg' | 'height_cm'>>;

  getInstitutions(): Promise<Institution[]>;
  getConnections(): Promise<InstitutionConnection[]>;
  connectInstitution(
    institutionId: string,
    consentTextVersion: string
  ): Promise<ConnectInstitutionResponse>;
  connectPublicInstitutions(
    institutionIds: string[],
    consentTextVersion: string
  ): Promise<ConnectPublicInstitutionsResponse>;
  authorizeInstitutionConnection(
    connectionId: string
  ): Promise<InstitutionConnection | null>;
  revokeConnection(connectionId: string): Promise<void>;

  getCaregiverLinks(patientId: string): Promise<CaregiverLink[]>;
  getCaregiverPermissions(
    caregiverLinkId: string
  ): Promise<CaregiverPermission[]>;

  getDocuments(
    patientId: string,
    category?: DataCategory | null
  ): Promise<MedicalRecord[]>;
  uploadDocument(
    patientId: string,
    input: UploadDocumentInput
  ): Promise<MedicalRecord>;

  getCategoryRecords(
    patientId: string,
    category: DataCategory,
    filters?: MedicalRecordFilters
  ): Promise<CategoryResult>;

  /** A self-uploaded document's original, streamed through the backend. */
  getOriginalDocument(documentId: string): Promise<Blob>;
  /** An institutional record's original, streamed live from the institution
   * through the backend (never stored). */
  getInstitutionalOriginal(
    record: MedicalRecord,
    patientId: string
  ): Promise<Blob>;

  getDataExports(patientId: string): Promise<DataExport[]>;
  requestExport(patientId: string, request: ExportRequest): Promise<DataExport>;
  /** Where the browser downloads a ready export from. */
  exportFileUrl(dataExport: DataExport): string;
}
