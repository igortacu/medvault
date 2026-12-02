// Document scanning: POST /ocr/scan reads a photo or PDF (Tesseract on the
// backend) and suggests how to file it; the patient reviews the suggestion and
// saves the same file with POST /documents/upload. Nothing is stored by a scan.

import type { DataCategory } from './types';
import { ApiError, rateLimitedFrom } from './errors';

const BASE_URL: string =
  (import.meta as unknown as { env?: Record<string, string> }).env
    ?.VITE_API_BASE_URL || '/api/v1';

const IS_MOCK = import.meta.env.MODE === 'mock';

/** Mirrors backend/app/documents/document_types.py (patient_info holds no documents). */
export const CATEGORY_DOCUMENT_TYPES: Record<
  Exclude<DataCategory, 'patient_info'>,
  string[]
> = {
  diagnoses: [
    'diagnosis_record',
    'consultation_report',
    'medical_examination_report',
    'progress_note',
    'medical_history',
    'surgical_history',
    'family_history',
  ],
  analyses: [
    'blood_test',
    'biochemistry_report',
    'urinalysis',
    'hormone_test',
    'microbiology_report',
    'pathology_report',
    'xray_report',
    'ultrasound_report',
    'ct_report',
    'mri_report',
    'ecg_report',
    'endoscopy_report',
    'radiology_images',
    'operative_report',
  ],
  prescriptions: [
    'prescription',
    'medication_record',
    'treatment_plan',
    'procedure_record',
  ],
  certificates: [
    'medical_examination_certificate',
    'illness_certificate',
    'vaccination_certificate',
    'fitness_certificate',
    'disability_certificate',
    'hospitalization_certificate',
    'birth_certificate',
    'pregnancy_certificate',
    'health_certificate',
  ],
  other_med_info: [
    'discharge_summary',
    'referral',
    'hospitalization_record',
    'allergy_record',
    'immunization_record',
    'pregnancy_record',
  ],
};

export type DocumentCategory = keyof typeof CATEGORY_DOCUMENT_TYPES;

export interface LabValue {
  name: string;
  value: string;
  unit: string | null;
  reference: string | null;
  flag: 'high' | 'low' | null;
}

export interface ScanResult {
  engine: string;
  languages: string;
  duration_ms: number;
  mime_type: string;
  /** Mean word confidence 0-100; null when every page had a text layer. */
  confidence: number | null;
  text: string;
  pages: {
    number: number;
    text: string;
    confidence: number | null;
    source: 'ocr' | 'text_layer';
  }[];
  suggestion: {
    category: DocumentCategory | null;
    document_type: string | null;
    document_date: string | null;
    specialty: string | null;
    issuer: string | null;
    doctor: string | null;
    matched_keywords: string[];
  };
  lab_values: LabValue[];
  medications: string[];
}

export interface SaveScanInput {
  category: DocumentCategory;
  documentType: string;
  title: string;
  documentDate: string | null;
  specialty: string;
  issuer: string;
  doctor: string;
}

export const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'application/pdf'];
export const MAX_FILE_BYTES = 10 * 1024 * 1024;

async function errorFrom(res: Response, path: string): Promise<Error> {
  if (res.status === 429) return rateLimitedFrom(res);
  let detail = '';
  try {
    detail = (await res.json())?.detail ?? '';
  } catch {
    // Not JSON: keep the generic message.
  }
  return new ApiError(
    typeof detail === 'string' && detail
      ? detail
      : `Request failed: POST ${path} (${res.status})`,
    res.status
  );
}

async function postForm<T>(path: string, form: FormData): Promise<T> {
  // No Content-Type header: the browser sets the multipart boundary.
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    body: form,
    credentials: 'include',
  });
  if (!res.ok) throw await errorFrom(res, path);
  return (await res.json()) as T;
}

const MOCK_RESULT: ScanResult = {
  engine: 'tesseract',
  languages: 'ron+rus+eng',
  duration_ms: 540,
  mime_type: 'image/png',
  confidence: 93.1,
  text: 'Laboratorul Clinic VitaLab\nHEMOLEUCOGRAMĂ COMPLETĂ\nData recoltării: 18.11.2026\nHemoglobină 109 L g/L 120 - 160\nLeucocite 11.8 H G/L 4.0 - 9.0\nMedic: Dr. Irina Cojocaru',
  pages: [],
  suggestion: {
    category: 'analyses',
    document_type: 'blood_test',
    document_date: '2026-11-18',
    specialty: 'Laboratory Medicine',
    issuer: 'Laboratorul Clinic VitaLab',
    doctor: 'Dr. Irina Cojocaru',
    matched_keywords: ['hemoleucograma'],
  },
  lab_values: [
    {
      name: 'Hemoglobină',
      value: '109',
      unit: 'g/L',
      reference: '120 – 160',
      flag: 'low',
    },
    {
      name: 'Leucocite',
      value: '11.8',
      unit: 'G/L',
      reference: '4.0 – 9.0',
      flag: 'high',
    },
  ],
  medications: [],
};

export async function scanDocument(file: File): Promise<ScanResult> {
  if (IS_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, 600));
    return MOCK_RESULT;
  }
  const form = new FormData();
  form.append('file', file);
  return postForm<ScanResult>('/ocr/scan', form);
}

/** Saves the scanned file into the signed-in patient's own vault. */
export async function saveScannedDocument(
  file: File,
  input: SaveScanInput
): Promise<{ id: string }> {
  if (IS_MOCK) return { id: 'mock-scan' };
  const form = new FormData();
  form.append('file', file);
  form.append('category', input.category);
  form.append('document_type', input.documentType);
  if (input.title.trim()) form.append('title', input.title.trim());
  if (input.documentDate) form.append('document_date', input.documentDate);
  if (input.specialty.trim()) form.append('specialty', input.specialty.trim());
  if (input.issuer.trim()) form.append('issuer', input.issuer.trim());
  if (input.doctor.trim()) form.append('doctor', input.doctor.trim());
  return postForm<{ id: string }>('/documents/upload', form);
}
