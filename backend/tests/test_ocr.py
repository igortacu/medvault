"""OCR scanning: field extraction rules and the /ocr/scan guards.

The extraction tests run on text shaped like real Tesseract output (including its
usual misreads), so they need no OCR engine. The end-to-end test renders a
synthetic document and OCRs it; it is skipped where Tesseract isn't installed.
"""
import asyncio
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

from fastapi import HTTPException

from app.ocr import engine, router
from app.ocr.extract import extract

BLOOD_TEST = """Laboratorul Clinic VitaLab
str. Pușkin 47, Chișinău
HEMOLEUCOGRAMĂ COMPLETĂ
Analiza generală a sângelui
Pacient: Ana Lungu
Data nașterii: 09.04.1987
Data recoltării: 18.11.2026
Investigație Rezultat Unități Interval de referință
Hemoglobină 109 L g/L 120 - 160
Leucocite 11.8H G/L 4.0-9.0
Trombocite 275 G/L 150 - 400
Glucoză 6.9 mmol/L 3.9 - 6.1
Medic: Dr. lrina Cojocaru
Medicina de laborator
"""

PRESCRIPTION = """Centrul de Sănătate Botanica
REȚETĂ MEDICALĂ
Formular nr. 1 · medicamente compensate
Pacient: Ana Lungu
Data: 20.11.2026
Rp.
. Lisinopril 10 mg, comprimate N30
câte 1 comprimat dimineața
2. Amlodipină 5 mg, comprimate N30
Medic: Dr. Victor Moraru
Medic de familie
"""

SPRAVKA = """Поликлиника Медикал Центр
МЕДИЦИНСКАЯ СПРАВКА
для предъявления по месту работы
Пациент: Ольга Петрова
Дата рождения: 03.12.1979
Дата: 25.11.2026
Общий анализ крови: гемоглобин 132 g/L, лейкоциты 7.1 G/L.
Врач: Др. Сергей Иванов
Терапевт
"""


class ExtractionTests(unittest.TestCase):
    def test_blood_test_values_units_ranges_and_flags(self):
        result = extract(BLOOD_TEST)
        s = result.suggestion
        self.assertEqual((s.category, s.document_type), ("analyses", "blood_test"))
        self.assertEqual(s.document_date, date(2026, 11, 18))  # not the birth date
        self.assertEqual(s.issuer, "Laboratorul Clinic VitaLab")
        self.assertEqual(s.doctor, "Dr. Irina Cojocaru")  # "lrina" misread fixed
        values = {v.name: v for v in result.lab_values}
        self.assertEqual(values["Hemoglobină"].flag, "low")  # printed L flag
        self.assertEqual(values["Hemoglobină"].unit, "g/L")
        self.assertEqual(values["Leucocite"].flag, "high")  # "11.8H", glued flag
        self.assertEqual(values["Trombocite"].unit, "G/L")  # not taken for a dose
        self.assertIsNone(values["Trombocite"].flag)
        self.assertEqual(values["Glucoză"].flag, "high")  # computed from the range
        self.assertEqual(values["Glucoză"].reference, "3.9 – 6.1")

    def test_prescription_lists_medications(self):
        result = extract(PRESCRIPTION)
        s = result.suggestion
        self.assertEqual((s.category, s.document_type), ("prescriptions", "prescription"))
        self.assertEqual(s.doctor, "Dr. Victor Moraru")  # not "MEDICALĂ ..."
        self.assertEqual(s.specialty, "Family Medicine")
        self.assertEqual(
            result.medications,
            ["Lisinopril 10 mg, comprimate N30", "Amlodipină 5 mg, comprimate N30"],
        )
        self.assertEqual(result.lab_values, [])

    def test_heading_wins_over_body_keywords(self):
        # The certificate quotes a blood test; its title still decides the type.
        s = extract(SPRAVKA).suggestion
        self.assertEqual(
            (s.category, s.document_type), ("certificates", "medical_examination_certificate")
        )
        self.assertEqual(s.document_date, date(2026, 11, 25))
        self.assertEqual(s.doctor, "Др. Сергей Иванов")

    def test_unrecognised_text_suggests_nothing(self):
        s = extract("Lorem ipsum dolor sit amet").suggestion
        self.assertIsNone(s.category)
        self.assertIsNone(s.document_type)


class FakeDB:
    def __init__(self):
        self.audit = []

    async def execute(self, statement, params=None):
        self.audit.append(params)

    async def commit(self):
        pass


class FakeUpload:
    def __init__(self, content: bytes):
        self.content = content

    async def read(self, size: int = -1) -> bytes:
        return self.content if size < 0 else self.content[:size]


def scan(content: bytes):
    ctx = SimpleNamespace(user_id="11111111-1111-1111-1111-111111111111", db=FakeDB())
    return ctx, asyncio.run(router.scan_document(file=FakeUpload(content), ctx=ctx))


class ScanGuardTests(unittest.TestCase):
    def assert_rejected(self, content: bytes, code: int):
        ctx = SimpleNamespace(user_id="11111111-1111-1111-1111-111111111111", db=FakeDB())
        with mock.patch.object(engine, "run") as run:
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(router.scan_document(file=FakeUpload(content), ctx=ctx))
            run.assert_not_called()  # never reaches the OCR engine
        self.assertEqual(caught.exception.status_code, code)
        # Only the outcomes audit_logs_outcome_check accepts, or the insert fails (500).
        self.assertIn(ctx.db.audit[-1]["outcome"], {"success", "denied", "failure"})

    def test_empty_file(self):
        self.assert_rejected(b"", 400)

    def test_wrong_type_by_magic_bytes(self):
        self.assert_rejected(b"GIF89a" + b"\x00" * 32, 415)

    def test_too_large(self):
        self.assert_rejected(b"%PDF-" + b"\x00" * (10 * 1024 * 1024), 413)

    def test_engine_missing_is_503(self):
        with mock.patch.object(engine, "run", side_effect=engine.OcrUnavailable()):
            with self.assertRaises(HTTPException) as caught:
                scan(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        self.assertEqual(caught.exception.status_code, 503)

    def test_audit_never_contains_text(self):
        result = engine.OcrResult(pages=[engine.OcrPage(1, BLOOD_TEST, 91.0, "ocr")])
        with mock.patch.object(engine, "run", return_value=result):
            ctx, response = scan(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        self.assertEqual(response.suggestion.document_type, "blood_test")
        self.assertNotIn("Ana Lungu", repr(ctx.db.audit))
        self.assertNotIn("109", repr(ctx.db.audit))


@unittest.skipUnless(engine.tesseract_path(), "Tesseract is not installed")
class EndToEndTests(unittest.TestCase):
    def test_synthetic_prescription_photo(self):
        from db.make_ocr_demo import DEMO_FILES
        from db.synthetic_docs import to_jpeg

        spec, _ = DEMO_FILES["02_reteta_foto.jpg"]
        result = engine.run(to_jpeg(spec, photo=True), "image/jpeg")
        s = extract(result.text).suggestion
        self.assertEqual(s.document_type, "prescription")
        self.assertEqual(s.document_date, date(2026, 11, 20))
        self.assertGreater(result.confidence or 0, 80)


if __name__ == "__main__":
    unittest.main()
