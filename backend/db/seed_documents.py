"""The dev seed's self-uploaded documents, each with its own synthetic original.

Every document is rendered by db.synthetic_docs from what it says (patient,
institution, doctor, values), in one of three forms, like real uploads:

* ``pdf``   - a born-digital PDF with a text layer (lab results, certificates)
* ``scan``  - an image-only PDF, as from a scanner (needs OCR to read)
* ``photo`` - a phone photo (JPEG) of a printout: prescriptions, pharmacy receipts

All people, staff, values and institution addresses are invented.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from uuid import UUID

from db.synthetic_docs import DocSpec, Patient, to_jpeg, to_pdf, to_scanned_pdf

D = datetime.date

FORMS = {
    "pdf": ("application/pdf", "pdf"),
    "scan": ("application/pdf", "pdf"),
    "photo": ("image/jpeg", "jpg"),
}


@dataclass
class SeedDocument:
    id: UUID
    patient: UUID
    category: str
    document_type: str
    title: str
    form: str  # pdf | scan | photo
    date: datetime.date
    issuer: str
    address: str
    doctor: str
    specialty: str | None = None
    lang: str = "ro"
    data: dict = field(default_factory=dict)
    uploaded_by: UUID | None = None  # defaults to the patient

    @property
    def mime(self) -> str:
        return FORMS[self.form][0]

    @property
    def ext(self) -> str:
        return FORMS[self.form][1]

    @property
    def object_key(self) -> str:
        return f"seed/{self.id}.{self.ext}"

    def render(self, patient: Patient) -> bytes:
        spec = DocSpec(
            kind=self.document_type, patient=patient, issued=self.date,
            issuer=self.issuer, issuer_address=self.address, doctor=self.doctor,
            specialty=self.specialty, lang=self.lang, seed=self.id.int % 10_000,
            data=self.data,
        )
        if self.form == "photo":
            return to_jpeg(spec, photo=True, dpi=110)
        if self.form == "scan":
            return to_scanned_pdf(spec, dpi=120)
        return to_pdf(spec)


def _id(n: int) -> UUID:
    return UUID(f"50000000-0000-0000-0000-{n:012d}")


# Institutions (fictional addresses) reused across documents.
CARDIO = ("IMSP Institutul de Cardiologie", "str. Nicolae Testemițanu 29/1, Chișinău")
VITALAB = ("Laboratorul Clinic VitaLab", "str. Pușkin 47, Chișinău · tel. 022 000 111")
BOTANICA = ("Centrul de Sănătate Botanica", "bd. Dacia 20, Chișinău")
TERRAMED = ("Centrul Medical Terramed", "str. Ion Creangă 12, Chișinău")
SCM3 = ("IMSP Spitalul Clinic Municipal nr. 3", "str. Melestiu 20, Chișinău")
FARMACIA = ("Farmacia Familiei", "str. București 61, Chișinău · CF 1003600012345")
ENDO = ("Centrul Republican de Diagnosticare Medicală", "str. Constantin Vârnav 13, Chișinău")
BALTI = ("IMSP Spitalul Clinic Municipal Bălți", "str. Decebal 101, Bălți")
POLI_RU = ("Поликлиника Медикал Центр", "ул. Измаил 88, Кишинёв")
LAB_RU = ("Лаборатория ВитаЛаб", "ул. Пушкина 47, Кишинёв")


def catalogue(p1, p2, p3, p4, p5, p6, p7, c1) -> list[SeedDocument]:
    """p1..p7 are the patients' ids (Maria, Ion, Elena, Ana, Sergiu, Olga, Natalia)."""
    return [
        # --- Maria Rusu: cardiology history, caregiver Andrei --------------------
        SeedDocument(_id(1), p1, "certificates", "illness_certificate",
                     "Certificat de concediu medical", "pdf", D(2026, 4, 2), *TERRAMED,
                     "Dr. Victor Moraru", "Medicina de familie",
                     data={"diagnosis": "Bronșită acută", "from": "28.03.2026", "to": "02.04.2026"}),
        SeedDocument(_id(2), p1, "prescriptions", "prescription",
                     "Rețetă Amoxicilină (fotografie)", "photo", D(2026, 5, 11), *BOTANICA,
                     "Dr. Ana Stratan", "Medicina generală", uploaded_by=c1,
                     data={"diagnosis": "Sinuzită acută",
                           "medications": [("Amoxicilină 500 mg, capsule N20", "câte 1 capsulă de 3 ori pe zi, 7 zile"),
                                           ("Paracetamol 500 mg, comprimate N10", "la nevoie, maximum 4 pe zi")]}),
        SeedDocument(_id(4), p1, "diagnoses", "diagnosis_record",
                     "Fișă de diagnostic — cardiologie", "pdf", D(2026, 3, 10), *CARDIO,
                     "Dr. Mihai Popa", "Cardiologie",
                     data={"body": ["Acuze: palpitații, dispnee la efort moderat.",
                                    "Diagnostic: Cardiopatie ischemică. Angină pectorală stabilă, CF II.",
                                    "Hipertensiune arterială gr. II, risc foarte înalt.",
                                    "", "Recomandări: Bisoprolol 5 mg dimineața, Atorvastatină 20 mg seara,",
                                    "control peste 3 luni cu profil lipidic și ECG."]}),
        SeedDocument(_id(5), p1, "analyses", "biochemistry_report",
                     "Profil lipidic — septembrie", "pdf", D(2026, 9, 14), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator",
                     data={"abnormal": {"Colesterol total": 6.4, "LDL-colesterol": 4.1}}),
        SeedDocument(_id(6), p1, "prescriptions", "medication_record",
                     "Bon farmacie — Amoxicilină", "photo", D(2026, 5, 11), *FARMACIA,
                     "Dr. Ana Stratan",
                     data={"items": [("Amoxicilină 500 mg N20", 1, 64.90), ("Paracetamol 500 mg N10", 1, 12.50)],
                           "compensation": 0.0}),
        SeedDocument(_id(7), p1, "analyses", "ecg_report",
                     "ECG — concluzie (scanat)", "scan", D(2026, 3, 10), *CARDIO,
                     "Dr. Mihai Popa", "Cardiologie",
                     data={"body": ["Ritm sinusal, FCC 78/min.", "Axa electrică a cordului deviată la stânga.",
                                    "Semne de hipertrofie ventriculară stângă.",
                                    "Modificări nespecifice ale repolarizării în V5-V6."]}),
        # --- Ion Popa: diabetes, caregiver Daniela ---------------------------------
        SeedDocument(_id(3), p2, "analyses", "blood_test",
                     "Hemoleucogramă — mai", "pdf", D(2026, 5, 20), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator",
                     data={"abnormal": {"Glucoză": 8.4, "VSH": 27}}),
        SeedDocument(_id(8), p2, "prescriptions", "prescription",
                     "Rețetă compensată — Metformină", "photo", D(2026, 6, 2), *BOTANICA,
                     "Dr. Victor Moraru", "Medic de familie",
                     data={"diagnosis": "Diabet zaharat tip 2",
                           "medications": [("Metformină 1000 mg, comprimate N60", "câte 1 comprimat de 2 ori pe zi, după masă"),
                                           ("Gliclazidă 60 mg, comprimate N30", "câte 1 comprimat dimineața")]}),
        SeedDocument(_id(9), p2, "analyses", "urinalysis",
                     "Sumarul urinei", "pdf", D(2026, 6, 1), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator",
                     data={"abnormal": {"Proteine": 0.3}}),
        SeedDocument(_id(10), p2, "other_med_info", "discharge_summary",
                     "Extras de externare (scanat)", "scan", D(2026, 2, 18), *SCM3,
                     "Dr. Mihai Botnaru", "Endocrinologie",
                     data={"body": ["Internat: 10.02.2026   Externat: 18.02.2026",
                                    "Diagnostic: Diabet zaharat tip 2, decompensat. Polineuropatie diabetică.",
                                    "Tratament: insulinoterapie de scurtă durată, ajustarea dozei de Metformină.",
                                    "La externare: glicemia à jeun 6,8 mmol/L.",
                                    "", "Recomandări: dietă, autocontrolul glicemiei, control la endocrinolog."]}),
        # --- Elena Ciobanu --------------------------------------------------------
        SeedDocument(_id(11), p3, "certificates", "vaccination_certificate",
                     "Certificat de vaccinare", "pdf", D(2026, 10, 5), *TERRAMED,
                     "Dr. Victor Moraru", "Medicina de familie",
                     data={"vaccines": [("Gripal (tetravalent)", "05.10.2026", "FL2611"),
                                        ("Td (difterie-tetanos)", "14.03.2025", "TD0425"),
                                        ("Hepatita B, doza 3", "02.09.2024", "HB3091")]}),
        SeedDocument(_id(12), p3, "diagnoses", "consultation_report",
                     "Consultație endocrinolog", "pdf", D(2026, 7, 22), *ENDO,
                     "Dr. Lilia Rotaru", "Endocrinologie",
                     data={"body": ["Motivul adresării: oboseală, creștere în greutate.",
                                    "TSH 6,2 mUI/L (crescut), FT4 în limitele normei.",
                                    "Concluzie: Hipotiroidie subclinică.",
                                    "", "Recomandări: L-tiroxină 25 mcg dimineața pe nemâncate,",
                                    "control TSH peste 8 săptămâni."]}),
        SeedDocument(_id(13), p3, "analyses", "blood_test",
                     "Analiza sângelui (fotografie)", "photo", D(2026, 7, 20), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator",
                     data={"abnormal": {"Hemoglobină": 112}}),
        # --- Ana Lungu: the OCR demo patient --------------------------------------
        SeedDocument(_id(14), p4, "analyses", "blood_test",
                     "Hemoleucogramă — august", "pdf", D(2026, 8, 12), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator"),
        SeedDocument(_id(15), p4, "prescriptions", "prescription",
                     "Rețetă — tratament hipertensiune", "photo", D(2026, 8, 15), *BOTANICA,
                     "Dr. Victor Moraru", "Medic de familie",
                     data={"diagnosis": "Hipertensiune arterială gr. I",
                           "medications": [("Lisinopril 10 mg, comprimate N30", "câte 1 comprimat dimineața, 30 de zile")]}),
        SeedDocument(_id(16), p4, "prescriptions", "medication_record",
                     "Bon farmacie — Lisinopril", "photo", D(2026, 8, 15), *FARMACIA,
                     "Dr. Victor Moraru",
                     data={"items": [("Lisinopril 10 mg N30", 1, 48.20), ("Magne B6 N50", 1, 115.00)],
                           "compensation": 0.5}),
        SeedDocument(_id(17), p4, "certificates", "medical_examination_certificate",
                     "Certificat medical pentru angajare", "pdf", D(2026, 1, 15), *TERRAMED,
                     "Dr. Victor Moraru", "Medicina de familie",
                     data={"purpose": "Pentru prezentare la locul de muncă",
                           "body": ["Examinată clinic și paraclinic.", "Nu prezintă contraindicații medicale.",
                                    "Aptă pentru activitate profesională în birou."]}),
        # --- Sergiu Ceban ---------------------------------------------------------
        SeedDocument(_id(18), p5, "diagnoses", "diagnosis_record",
                     "Fișă de diagnostic — gastroenterologie", "pdf", D(2026, 9, 3), *BALTI,
                     "Dr. Nicolae Ursu", "Gastroenterologie",
                     data={"body": ["Acuze: dureri epigastrice, pirozis.",
                                    "Endoscopie: gastrită antrală eritematoasă. Test H. pylori pozitiv.",
                                    "Diagnostic: Gastrită cronică asociată H. pylori.",
                                    "", "Tratament de eradicare 14 zile; control peste 6 săptămâni."]}),
        SeedDocument(_id(19), p5, "analyses", "biochemistry_report",
                     "Analize biochimice (scanat)", "scan", D(2026, 9, 1), *VITALAB,
                     "Dr. Irina Cojocaru", "Medicina de laborator",
                     data={"abnormal": {"ALT": 58, "AST": 47}}),
        SeedDocument(_id(20), p5, "other_med_info", "referral",
                     "Bilet de trimitere la cardiolog", "pdf", D(2026, 9, 3), *BALTI,
                     "Dr. Nicolae Ursu", "Gastroenterologie",
                     data={"body": ["Se trimite la: consultația medicului cardiolog.",
                                    "Motivul: tensiune arterială crescută la ultimele 3 vizite (150/95 mmHg).",
                                    "Investigații anexate: ECG, profil lipidic."]}),
        SeedDocument(_id(21), p5, "prescriptions", "prescription",
                     "Rețetă — eradicare H. pylori", "photo", D(2026, 9, 3), *BALTI,
                     "Dr. Nicolae Ursu", "Gastroenterologie",
                     data={"diagnosis": "Gastrită cronică H. pylori pozitivă",
                           "medications": [("Omeprazol 20 mg, capsule N28", "câte 1 capsulă de 2 ori pe zi, 14 zile"),
                                           ("Amoxicilină 1000 mg, comprimate N28", "câte 1 comprimat de 2 ori pe zi, 14 zile"),
                                           ("Claritromicină 500 mg, comprimate N28", "câte 1 comprimat de 2 ori pe zi, 14 zile")]}),
        # --- Ольга Петрова: Russian-language documents ----------------------------
        SeedDocument(_id(22), p6, "analyses", "blood_test",
                     "Общий анализ крови", "pdf", D(2026, 10, 10), *LAB_RU,
                     "Др. Сергей Иванов", "Лабораторная диагностика", lang="ru",
                     data={"abnormal": {"Лейкоциты": 10.6, "СОЭ": 24}}),
        SeedDocument(_id(23), p6, "certificates", "medical_examination_certificate",
                     "Медицинская справка (фото)", "photo", D(2026, 11, 25), *POLI_RU,
                     "Др. Сергей Иванов", "Терапевт", lang="ru",
                     data={"purpose": "для предъявления по месту работы",
                           "body": ["Диагноз: ОРВИ, лёгкое течение.",
                                    "Освобождена от работы с 20.11.2026 по 25.11.2026.",
                                    "К работе приступить 26.11.2026."]}),
        SeedDocument(_id(24), p6, "prescriptions", "prescription",
                     "Рецепт (фото)", "photo", D(2026, 10, 12), *POLI_RU,
                     "Др. Сергей Иванов", "Терапевт", lang="ru",
                     data={"diagnosis": "Острый бронхит",
                           "medications": [("Азитромицин 500 мг, таблетки N3", "по 1 таблетке в день, 3 дня"),
                                           ("Амброксол 30 мг, таблетки N20", "по 1 таблетке 3 раза в день")]}),
        # --- Natalia Grosu --------------------------------------------------------
        SeedDocument(_id(25), p7, "analyses", "ultrasound_report",
                     "Ecografie abdominală", "pdf", D(2026, 6, 30), *SCM3,
                     "Dr. Elena Vrabie", "Imagistică medicală",
                     data={"body": ["Ficatul: dimensiuni normale, structură omogenă.",
                                    "Colecist: fără calculi. Pancreas: vizualizat parțial, fără modificări.",
                                    "Rinichii: dimensiuni și ecostructură normale.",
                                    "Concluzie: fără modificări patologice ecografice."]}),
        SeedDocument(_id(26), p7, "certificates", "vaccination_certificate",
                     "Certificat de vaccinare", "pdf", D(2026, 3, 3), *TERRAMED,
                     "Dr. Victor Moraru", "Medicina de familie",
                     data={"vaccines": [("ROR (rujeolă-oreion-rubeolă)", "03.03.2026", "MMR2603"),
                                        ("Gripal (tetravalent)", "12.10.2025", "FL2510")]}),
        SeedDocument(_id(27), p7, "other_med_info", "discharge_summary",
                     "Extras de externare — apendicectomie", "pdf", D(2026, 7, 4), *SCM3,
                     "Dr. Andrei Lupu", "Chirurgie generală",
                     data={"body": ["Internată: 30.06.2026   Externată: 04.07.2026",
                                    "Diagnostic: Apendicită acută flegmonoasă.",
                                    "Intervenție: apendicectomie laparoscopică, 01.07.2026.",
                                    "Evoluție postoperatorie favorabilă.",
                                    "", "Recomandări: evitarea efortului fizic 4 săptămâni, scoaterea firelor peste 7 zile."]}),
    ]
