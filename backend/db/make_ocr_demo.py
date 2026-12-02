"""Write the OCR demo files (synthetic people and values) to a folder.

    python -m db.make_ocr_demo ../demo/ocr     (from backend/, or in the container)

1. Romanian blood test, clean scan (PNG): shows lab-value extraction with H/L flags.
2. Romanian prescription, phone photo (JPEG): tilted, shadowed; shows medications.
3. Russian medical certificate, phone photo (JPEG): shows the Cyrillic model.
4. Bonus: Romanian discharge summary as an image-only scanned PDF.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from db.synthetic_docs import DocSpec, Patient, to_jpeg, to_png, to_scanned_pdf

DEMO_PATIENT = Patient("Ana Lungu", date(1987, 4, 9), "2009876543210")
DEMO_PATIENT_RU = Patient("Ольга Петрова", date(1979, 12, 3), "2004567890123")

DEMO_FILES = {
    "01_hemoleucograma_scan.png": (
        DocSpec(
            kind="blood_test", patient=DEMO_PATIENT, issued=date(2026, 11, 18),
            issuer="Laboratorul Clinic VitaLab", issuer_address="str. Pușkin 47, Chișinău · tel. 022 000 111",
            doctor="Dr. Irina Cojocaru", specialty="Medicina de laborator", seed=11,
            data={"abnormal": {"Hemoglobină": 109, "Leucocite": 11.8, "Glucoză": 6.9},
                  "comment": "Valorile marcate H/L sunt în afara intervalului de referință."},
        ),
        "png",
    ),
    "02_reteta_foto.jpg": (
        DocSpec(
            kind="prescription", patient=DEMO_PATIENT, issued=date(2026, 11, 20),
            issuer="Centrul de Sănătate Botanica", issuer_address="bd. Dacia 20, Chișinău",
            doctor="Dr. Victor Moraru", specialty="Medic de familie", seed=7,
            data={"diagnosis": "Hipertensiune arterială gr. I",
                  "medications": [
                      ("Lisinopril 10 mg, comprimate N30", "câte 1 comprimat dimineața, 30 de zile"),
                      ("Amlodipină 5 mg, comprimate N30", "câte 1 comprimat seara, 30 de zile"),
                      ("Aspirină Cardio 75 mg, comprimate N28", "câte 1 comprimat după masă"),
                  ]},
        ),
        "photo",
    ),
    "03_spravka_ru_foto.jpg": (
        DocSpec(
            kind="medical_examination_certificate", patient=DEMO_PATIENT_RU, issued=date(2026, 11, 25),
            issuer="Поликлиника Медикал Центр", issuer_address="ул. Измаил 88, Кишинёв",
            doctor="Др. Сергей Иванов", specialty="Терапевт", lang="ru", seed=3,
            data={"purpose": "для предъявления по месту работы",
                  "body": ["Диагноз: ОРВИ, лёгкое течение.",
                           "Освобождена от работы с 20.11.2026 по 25.11.2026.",
                           "К работе приступить 26.11.2026.",
                           "Общий анализ крови: гемоглобин 132 g/L, лейкоциты 7.1 G/L."]},
        ),
        "photo",
    ),
    "04_extras_externare_scan.pdf": (
        DocSpec(
            kind="discharge_summary", patient=DEMO_PATIENT, issued=date(2026, 10, 30),
            issuer="IMSP Spitalul Clinic Municipal nr. 3", issuer_address="str. Melestiu 20, Chișinău",
            doctor="Dr. Mihai Botnaru", specialty="Cardiologie", seed=5,
            data={"body": ["Internat: 24.10.2026   Externat: 30.10.2026",
                           "Diagnostic clinic: Hipertensiune arterială gr. II, risc înalt.",
                           "Tratament efectuat: Enalapril, Indapamidă, regim hiposodat.",
                           "Starea la externare: ameliorată, TA 130/80 mmHg.",
                           "",
                           "Recomandări: control la medicul de familie peste 10 zile;",
                           "monitorizarea tensiunii arteriale de 2 ori pe zi."]},
        ),
        "scanned_pdf",
    ),
}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "ocr-demo")
    out.mkdir(parents=True, exist_ok=True)
    for name, (spec, form) in DEMO_FILES.items():
        if form == "png":
            data = to_png(spec, dpi=200)
        elif form == "photo":
            data = to_jpeg(spec, photo=True, dpi=150)
        else:
            data = to_scanned_pdf(spec, dpi=150)
        (out / name).write_bytes(data)
        print(f"  {name:<32} {len(data) // 1024} KB")


if __name__ == "__main__":
    main()
