import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Copy,
  FileText,
  Gauge,
  Languages,
  Pill,
  RotateCcw,
  ScanLine,
  Sparkles,
  Timer,
  Upload,
} from 'lucide-react';
import { Card } from '../../components/Card.tsx';
import { Button } from '../../components/Button.tsx';
import { Badge } from '../../components/Badge.tsx';
import { Input } from '../../components/Input.tsx';
import { FormField } from '../../components/Formfield.tsx';
import { useToast } from '../../components/Toast.tsx';
import { cn } from '../../lib/cn.ts';
import {
  ACCEPTED_TYPES,
  CATEGORY_DOCUMENT_TYPES,
  MAX_FILE_BYTES,
  saveScannedDocument,
  scanDocument,
  type DocumentCategory,
  type ScanResult,
} from '../../api/scanService.ts';
import { RateLimited } from '../../api/errors.ts';
import { documentTypeLabel } from '../documents/recordLabels.ts';
import { categoryLabel } from '../caregiver/categoryLabels.ts';
import { TAB_PATHS } from '../../lib/recipientAccess.ts';
import { useDatasetStore } from '../../store/datasetStore.ts';

const CATEGORIES = Object.keys(CATEGORY_DOCUMENT_TYPES) as DocumentCategory[];

const TAB_OF: Record<DocumentCategory, keyof typeof TAB_PATHS> = {
  diagnoses: 'diagnostics',
  analyses: 'diagnostics',
  prescriptions: 'prescriptions',
  certificates: 'certificates',
  other_med_info: 'otherMedicalInfo',
};

interface Draft {
  category: DocumentCategory;
  documentType: string;
  title: string;
  documentDate: string;
  specialty: string;
  issuer: string;
  doctor: string;
}

function draftFrom(result: ScanResult): Draft {
  const s = result.suggestion;
  const category = s.category ?? 'diagnoses';
  const documentType = s.document_type ?? CATEGORY_DOCUMENT_TYPES[category][0];
  const title = [documentTypeLabel(documentType), s.issuer]
    .filter(Boolean)
    .join(' — ');
  return {
    category,
    documentType,
    title,
    documentDate: s.document_date ?? '',
    specialty: s.specialty ?? '',
    issuer: s.issuer ?? '',
    doctor: s.doctor ?? '',
  };
}

const selectClass =
  'h-11 w-full rounded-xl border border-ink-400/30 bg-white px-3 font-sans text-sm text-ink-900 ' +
  'focus:border-primary-500 focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-1';

function ScanDocument() {
  const { t } = useTranslation(['scan', 'common', 'nav']);
  const { showToast } = useToast();
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const loadCategory = useDatasetStore((state) => state.loadCategory);

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<DocumentCategory | null>(null);

  const previewUrl = useMemo(
    () =>
      file && file.type.startsWith('image/') ? URL.createObjectURL(file) : null,
    [file]
  );
  useEffect(
    () => () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    },
    [previewUrl]
  );

  function reset() {
    setFile(null);
    setResult(null);
    setDraft(null);
    setSaved(null);
    setFileError(null);
    if (inputRef.current) inputRef.current.value = '';
  }

  function choose(next: File | undefined) {
    if (!next) return;
    reset();
    if (!ACCEPTED_TYPES.includes(next.type)) {
      setFileError(t('errors.type'));
      return;
    }
    if (next.size > MAX_FILE_BYTES) {
      setFileError(t('errors.size'));
      return;
    }
    setFile(next);
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  }

  async function runScan() {
    if (!file) return;
    setScanning(true);
    setFileError(null);
    try {
      const scanned = await scanDocument(file);
      setResult(scanned);
      setDraft(draftFrom(scanned));
    } catch (error) {
      setFileError(
        error instanceof RateLimited
          ? t('errors.rateLimited')
          : error instanceof Error && error.message
            ? error.message
            : t('errors.scan')
      );
    } finally {
      setScanning(false);
    }
  }

  async function save() {
    if (!file || !draft) return;
    setSaving(true);
    try {
      await saveScannedDocument(file, {
        ...draft,
        documentDate: draft.documentDate || null,
      });
      setSaved(draft.category);
      void loadCategory(TAB_OF[draft.category]);
      showToast({
        variant: 'success',
        title: t('saved.title'),
        description: t('saved.description', {
          tab: t(`nav:${TAB_OF[draft.category]}`),
        }),
      });
    } catch (error) {
      showToast({
        variant: 'error',
        title: t('errors.save'),
        description:
          error instanceof Error && error.message
            ? error.message
            : t('common:pleaseTryAgain'),
      });
    } finally {
      setSaving(false);
    }
  }

  const update = (patch: Partial<Draft>) =>
    setDraft((current) => (current ? { ...current, ...patch } : current));

  return (
    <div className="px-4 py-6 sm:px-6 lg:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 font-display text-xl font-semibold text-ink-900">
            <ScanLine
              size={22}
              className="text-primary-600"
              aria-hidden="true"
            />
            {t('title')}
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-ink-400">{t('subtitle')}</p>
        </div>
        {(file || result) && (
          <Button variant="ghost" size="sm" onClick={reset}>
            <RotateCcw size={14} aria-hidden="true" />
            {t('scanAnother')}
          </Button>
        )}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* Left: the file */}
        <div className="space-y-4">
          {!file ? (
            <label
              htmlFor="scan-file"
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={cn(
                'flex min-h-72 cursor-pointer flex-col items-center justify-center gap-3 rounded-card border-2 border-dashed bg-white p-8 text-center transition-colors',
                dragging
                  ? 'border-primary-500 bg-primary-50'
                  : 'border-ink-400/30 hover:border-primary-500 hover:bg-primary-50/50'
              )}
            >
              <span className="flex h-14 w-14 items-center justify-center rounded-full bg-primary-50 text-primary-600">
                <Upload size={26} aria-hidden="true" />
              </span>
              <span className="font-sans text-base font-medium text-ink-900">
                {t('drop.title')}
              </span>
              <span className="text-sm text-ink-400">{t('drop.hint')}</span>
              <span className="mt-2 inline-flex h-10 items-center rounded-pill bg-primary-600 px-5 text-sm font-medium text-white">
                {t('drop.button')}
              </span>
            </label>
          ) : (
            <Card className="overflow-hidden p-0">
              {previewUrl ? (
                <img
                  src={previewUrl}
                  alt={t('previewAlt')}
                  className="max-h-[32rem] w-full bg-ink-900/5 object-contain"
                />
              ) : (
                <div className="flex h-56 flex-col items-center justify-center gap-2 bg-primary-50 text-primary-600">
                  <FileText size={40} aria-hidden="true" />
                  <span className="text-sm font-medium">PDF</span>
                </div>
              )}
              <div className="flex items-center justify-between gap-3 border-t border-ink-400/10 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink-900">
                    {file.name}
                  </p>
                  <p className="text-xs text-ink-400">
                    {(file.size / 1024).toFixed(0)} KB
                  </p>
                </div>
                {!result && (
                  <Button onClick={runScan} isLoading={scanning}>
                    <ScanLine size={16} aria-hidden="true" />
                    {scanning ? t('scanning') : t('scan')}
                  </Button>
                )}
              </div>
            </Card>
          )}
          <input
            ref={inputRef}
            id="scan-file"
            type="file"
            accept={ACCEPTED_TYPES.join(',')}
            className="sr-only"
            onChange={(e) => choose(e.target.files?.[0])}
          />
          {fileError && (
            <p
              role="alert"
              className="flex items-start gap-2 rounded-xl bg-coral-400/10 px-4 py-3 text-sm text-coral-500"
            >
              <AlertTriangle
                size={16}
                className="mt-0.5 shrink-0"
                aria-hidden="true"
              />
              {fileError}
            </p>
          )}
          {!file && (
            <Card className="space-y-2 text-sm text-ink-600">
              <p className="font-medium text-ink-900">{t('how.title')}</p>
              <ol className="list-decimal space-y-1 pl-5">
                <li>{t('how.step1')}</li>
                <li>{t('how.step2')}</li>
                <li>{t('how.step3')}</li>
              </ol>
              <p className="pt-1 text-xs text-ink-400">{t('how.privacy')}</p>
            </Card>
          )}
        </div>

        {/* Right: the result */}
        <div className="space-y-4">
          {scanning && (
            <Card className="flex items-center gap-4">
              <span className="relative flex h-10 w-10 items-center justify-center rounded-full bg-primary-50 text-primary-600">
                <ScanLine
                  size={20}
                  className="animate-pulse"
                  aria-hidden="true"
                />
              </span>
              <div>
                <p className="font-medium text-ink-900">{t('scanning')}</p>
                <p className="text-sm text-ink-400">{t('scanningHint')}</p>
              </div>
            </Card>
          )}

          {!result && !scanning && (
            <Card className="flex min-h-72 flex-col items-center justify-center gap-2 text-center">
              <Sparkles
                size={28}
                className="text-primary-500"
                aria-hidden="true"
              />
              <p className="font-medium text-ink-900">{t('empty.title')}</p>
              <p className="max-w-sm text-sm text-ink-400">
                {t('empty.description')}
              </p>
            </Card>
          )}

          {result && draft && (
            <>
              <div
                className="flex flex-wrap gap-2"
                aria-label={t('stats.label')}
              >
                <Badge variant="success" className="gap-1.5 px-3 py-1">
                  <Gauge size={13} aria-hidden="true" />
                  {result.confidence === null
                    ? t('stats.textLayer')
                    : t('stats.confidence', {
                        value: Math.round(result.confidence),
                      })}
                </Badge>
                <Badge variant="neutral" className="gap-1.5 px-3 py-1">
                  <Timer size={13} aria-hidden="true" />
                  {t('stats.duration', {
                    value: (result.duration_ms / 1000).toFixed(1),
                  })}
                </Badge>
                <Badge variant="neutral" className="gap-1.5 px-3 py-1">
                  <Languages size={13} aria-hidden="true" />
                  Tesseract ·{' '}
                  {result.languages.replace(/\+/g, ' / ').toUpperCase()}
                </Badge>
                {result.pages.length > 1 && (
                  <Badge variant="neutral" className="px-3 py-1">
                    {t('stats.pages', { count: result.pages.length })}
                  </Badge>
                )}
              </div>

              <Card>
                <div className="mb-4 flex items-center justify-between gap-2">
                  <h2 className="font-display text-base font-semibold text-ink-900">
                    {t('detected.title')}
                  </h2>
                  {result.suggestion.document_type ? (
                    <Badge variant="active">
                      {documentTypeLabel(result.suggestion.document_type)}
                    </Badge>
                  ) : (
                    <Badge variant="warning">{t('detected.unknown')}</Badge>
                  )}
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <FormField label={t('fields.category')}>
                    <select
                      className={selectClass}
                      value={draft.category}
                      onChange={(e) => {
                        const category = e.target.value as DocumentCategory;
                        update({
                          category,
                          documentType: CATEGORY_DOCUMENT_TYPES[category][0],
                        });
                      }}
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>
                          {categoryLabel(c)}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  <FormField label={t('fields.type')}>
                    <select
                      className={selectClass}
                      value={draft.documentType}
                      onChange={(e) => update({ documentType: e.target.value })}
                    >
                      {CATEGORY_DOCUMENT_TYPES[draft.category].map((code) => (
                        <option key={code} value={code}>
                          {documentTypeLabel(code)}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  <div className="sm:col-span-2">
                    <FormField label={t('fields.title')}>
                      <Input
                        value={draft.title}
                        maxLength={200}
                        onChange={(e) => update({ title: e.target.value })}
                      />
                    </FormField>
                  </div>
                  <FormField label={t('fields.date')}>
                    <Input
                      type="date"
                      value={draft.documentDate}
                      onChange={(e) => update({ documentDate: e.target.value })}
                    />
                  </FormField>
                  <FormField label={t('fields.doctor')}>
                    <Input
                      value={draft.doctor}
                      maxLength={120}
                      onChange={(e) => update({ doctor: e.target.value })}
                    />
                  </FormField>
                  <FormField label={t('fields.issuer')}>
                    <Input
                      value={draft.issuer}
                      maxLength={120}
                      onChange={(e) => update({ issuer: e.target.value })}
                    />
                  </FormField>
                  <FormField label={t('fields.specialty')}>
                    <Input
                      value={draft.specialty}
                      maxLength={80}
                      onChange={(e) => update({ specialty: e.target.value })}
                    />
                  </FormField>
                </div>

                <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-ink-400/10 pt-4">
                  {saved ? (
                    <>
                      <span className="flex items-center gap-2 text-sm font-medium text-primary-700">
                        <CheckCircle2 size={18} aria-hidden="true" />
                        {t('saved.title')}
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => navigate(TAB_PATHS[TAB_OF[saved]])}
                      >
                        {t('saved.open', { tab: t(`nav:${TAB_OF[saved]}`) })}
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button onClick={save} isLoading={saving}>
                        {t('save')}
                      </Button>
                      <p className="text-xs text-ink-400">{t('saveHint')}</p>
                    </>
                  )}
                </div>
              </Card>

              {result.lab_values.length > 0 && (
                <Card>
                  <h2 className="mb-3 font-display text-base font-semibold text-ink-900">
                    {t('lab.title', { count: result.lab_values.length })}
                  </h2>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-ink-400/15 text-xs text-ink-400">
                          <th className="py-2 pr-3 font-medium">
                            {t('lab.test')}
                          </th>
                          <th className="py-2 pr-3 font-medium">
                            {t('lab.result')}
                          </th>
                          <th className="py-2 pr-3 font-medium">
                            {t('lab.reference')}
                          </th>
                          <th className="py-2 font-medium">
                            {t('lab.status')}
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.lab_values.map((v) => (
                          <tr
                            key={`${v.name}-${v.value}`}
                            className="border-b border-ink-400/10 last:border-0"
                          >
                            <td className="py-2 pr-3 text-ink-900">{v.name}</td>
                            <td
                              className={cn(
                                'py-2 pr-3 font-medium',
                                v.flag ? 'text-coral-500' : 'text-ink-900'
                              )}
                            >
                              {v.value}{' '}
                              <span className="font-normal text-ink-400">
                                {v.unit}
                              </span>
                            </td>
                            <td className="py-2 pr-3 text-ink-600">
                              {v.reference ?? '—'}
                            </td>
                            <td className="py-2">
                              {v.flag === 'high' ? (
                                <Badge variant="danger" className="gap-1">
                                  <ArrowUp size={12} aria-hidden="true" />
                                  {t('lab.high')}
                                </Badge>
                              ) : v.flag === 'low' ? (
                                <Badge variant="warning" className="gap-1">
                                  <ArrowDown size={12} aria-hidden="true" />
                                  {t('lab.low')}
                                </Badge>
                              ) : v.reference ? (
                                <Badge variant="success">
                                  {t('lab.normal')}
                                </Badge>
                              ) : null}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}

              {result.medications.length > 0 && (
                <Card>
                  <h2 className="mb-3 font-display text-base font-semibold text-ink-900">
                    {t('meds.title', { count: result.medications.length })}
                  </h2>
                  <ul className="space-y-2">
                    {result.medications.map((m) => (
                      <li
                        key={m}
                        className="flex items-start gap-2 text-sm text-ink-900"
                      >
                        <Pill
                          size={16}
                          className="mt-0.5 shrink-0 text-primary-600"
                          aria-hidden="true"
                        />
                        {m}
                      </li>
                    ))}
                  </ul>
                </Card>
              )}

              <Card>
                <details>
                  <summary className="cursor-pointer font-display text-base font-semibold text-ink-900">
                    {t('text.title')}
                  </summary>
                  <div className="mt-3 flex justify-end">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        void navigator.clipboard?.writeText(result.text);
                        showToast({ variant: 'info', title: t('text.copied') });
                      }}
                    >
                      <Copy size={14} aria-hidden="true" />
                      {t('text.copy')}
                    </Button>
                  </div>
                  <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-primary-50/60 p-4 font-mono text-xs leading-relaxed text-ink-900">
                    {result.text || t('text.empty')}
                  </pre>
                </details>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default ScanDocument;
