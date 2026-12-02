/**
 * Mirrors the backend sign-up field rules (auth/validation.py) so mistakes show up
 * as the user types. The backend is authoritative and still validates everything.
 * Each validator returns an error message in the active language, or null when
 * the value is fine.
 */

import i18n from '../../i18n';

const NAME_RE = /^\p{L}+(?:[ '’-]\p{L}+)*$/u;
const PHONE_RE = /^\+373[0-9]{8}$/;
// Same rule as the backend (validation.normalize_email) and the users_email_format CHECK.
const EMAIL_RE = /^[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}$/;
const EMAIL_MAX = 254;

export function validateName(value: string): string | null {
  const name = value.normalize('NFC').trim();
  if (!name) return i18n.t('auth:validation.required');
  if (name.length < 2 || name.length > 50) {
    return i18n.t('auth:validation.nameLength');
  }
  if (!NAME_RE.test(name)) {
    return i18n.t('auth:validation.nameChars');
  }
  return null;
}

/** Accept +373XXXXXXXX, 373XXXXXXXX, 00373XXXXXXXX or 0XXXXXXXX; return +373XXXXXXXX or null. */
export function normalizePhone(value: string): string | null {
  let raw = value.replace(/[\s\-().]/g, '');
  if (raw.startsWith('00373')) raw = '+' + raw.slice(2);
  else if (raw.startsWith('373')) raw = '+' + raw;
  else if (/^0[0-9]{8}$/.test(raw)) raw = '+373' + raw.slice(1);
  return PHONE_RE.test(raw) ? raw : null;
}

export function validatePhone(value: string): string | null {
  return normalizePhone(value) ? null : i18n.t('auth:validation.phone');
}

/** Trim and lowercase; return the address, or null when the backend would refuse it. */
export function normalizeEmail(value: string): string | null {
  const raw = value.trim().toLowerCase();
  if (raw.length > EMAIL_MAX || raw.includes('..') || !EMAIL_RE.test(raw)) {
    return null;
  }
  return raw;
}

export function validateEmail(value: string): string | null {
  if (!value.trim()) return i18n.t('auth:validation.required');
  return normalizeEmail(value) ? null : i18n.t('auth:validation.email');
}

// Control digit of an IDNP: the first 12 digits weighted 7, 3, 1, ... summed mod 10
// (backend/app/auth/idnp.py).
const IDNP_WEIGHTS = [7, 3, 1, 7, 3, 1, 7, 3, 1, 7, 3, 1];

/** An IDNP (Moldovan personal number) is exactly 13 digits. */
export const IDNP_LENGTH = 13;

/** An IDNP is 13 digits; spaces typed while copying it are ignored. */
export function normalizeIdnp(value: string): string {
  return value.replace(/\s+/g, '');
}

/**
 * What the IDNP field keeps while typing: separators (spaces, dashes, dots)
 * dropped and never more than 13 characters. Letters stay, so validation can
 * say the IDNP is digits only rather than silently eating a typo.
 */
export function cleanIdnpInput(value: string): string {
  return value.replace(/[\s.-]+/g, '').slice(0, IDNP_LENGTH);
}

export function idnpChecksumOk(idnp: string): boolean {
  if (!/^\d{13}$/.test(idnp)) return false;
  const sum = IDNP_WEIGHTS.reduce((acc, w, i) => acc + Number(idnp[i]) * w, 0);
  return sum % 10 === Number(idnp[12]);
}

export function validateIdnp(value: string): string | null {
  const idnp = normalizeIdnp(value);
  if (!idnp) return i18n.t('auth:validation.idnpRequired');
  if (!/^\d+$/.test(idnp)) return i18n.t('auth:validation.idnpDigits');
  if (idnp.length !== IDNP_LENGTH) return i18n.t('auth:validation.idnpLength');
  if (!idnpChecksumOk(idnp)) return i18n.t('auth:validation.idnpChecksum');
  return null;
}

/** Local calendar date as YYYY-MM-DD, the format of <input type="date">. */
export function isoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function validateDob(value: string, today = new Date()): string | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value))
    return i18n.t('auth:validation.dobRequired');
  if (value > isoDate(today)) return i18n.t('auth:validation.dobFuture');
  const oldest = new Date(today);
  oldest.setFullYear(today.getFullYear() - 120);
  if (value < isoDate(oldest)) return i18n.t('auth:validation.dobInvalid');
  return null;
}

export function validateConfirm(
  password: string,
  confirm: string
): string | null {
  if (!confirm) return i18n.t('auth:validation.confirmRequired');
  return password === confirm
    ? null
    : i18n.t('auth:validation.confirmMismatch');
}
