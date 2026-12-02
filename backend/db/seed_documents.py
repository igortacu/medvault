"""The dev seed's self-uploaded documents, each with its own synthetic original.

Every document is rendered by db.synthetic_docs from what it says (patient,
institution, doctor, values), in one of three forms, like real uploads:

* ``pdf``   - a born-digital PDF with a text layer (lab results, certificates)
* ``scan``  - an image-only PDF, as from a scanner (needs OCR to read)
* ``photo`` - a phone photo (JPEG) of a printout: prescriptions, pharmacy receipts

Documents 1-16 are the Maria showcase (Maria, Ion, Elena, Martin); 17 onwards add
to Maria's and Elena's vaults and fill the OCR demo patients' (Ana, Sergiu, Olga,
Natalia). All people, staff, values and institution addresses are invented.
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

# Printed in the letterhead (institution, address). The stored issuer_name may be
# None (a self-upload without one); the page still needs a letterhead.
CARDIO = ("IMSP Institutul de Cardiologie", "str. Nicolae Testemițanu 29/1, Chișinău")
VITALAB = ("Laboratorul Clinic VitaLab", "str. Pușkin 47, Chișinău · tel. 022 000 111")
BOTANICA = ("Centrul de Sănătate Botanica", "bd. Dacia 20, Chișinău")
TERRAMED = ("Terramed", "str. Ion Creangă 12, Chișinău")
MEDPARK = ("Medpark", "str. Andrei Doga 24/1, Chișinău")
MOSNEAGA = ("Spitalul Clinic Republican „Timofei Moșneaga”", "str. Nicolae Testemițanu 29, Chișinău")
SCM3 = ("IMSP Spitalul Clinic Municipal nr. 3", "str. Melestiu 20, Chișinău")
FARMACIA = ("Farmacia Familiei", "str. București 61, Chișinău · CF 1003600012345")
ENDO = ("Centrul Republican de Diagnosticare Medicală", "str. Constantin Vârnav 13, Chișinău")
BALTI = ("Spitalul Clinic Municipal Bălți", "str. Decebal 101, Bălți")
POLI_RU = ("Поликлиника Медикал Центр", "ул. Измаил 88, Кишинёв")
LAB_RU = ("Лаборатория ВитаЛаб", "ул. Пушкина 47, Кишинёв")


@dataclass
class SeedDocument:
    id: UUID
    patient: UUID
    category: str
    document_type: str
    title: str
    form: str  # pdf | scan | photo
    date: datetime.date
    specialty: str | None
    issuer: str | None  # stored issuer_name
    doctor: str | None  # stored practitioner_name
    letterhead: tuple[str, str] = VITALAB
    lang: str = "ro"
    data: dict = field(default_factory=dict)
    uploaded_by: UUID | None = None  # defaults to the patient
    template: str | None = None  # defaults to the document type
    printed_doctor: str = "Dr. Irina Cojocaru"  # when no doctor is stored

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
        issuer, address = self.letterhead
        spec = DocSpec(
            kind=self.template or self.document_type, patient=patient, issued=self.date,
            issuer=issuer, issuer_address=address,
            doctor=self.doctor or self.printed_doctor,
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


def _at(n, patient, category, dtype, title, form, date, place, doctor, specialty, **kw):
    """A document whose stored issuer is the institution printed on it."""
    return SeedDocument(_id(n), patient, category, dtype, title, form, date, specialty,
                        place[0], doctor, letterhead=place, **kw)


def catalogue(p1, p2, p3, p4, p5, p6, p7, p8, c1) -> list[SeedDocument]:
    """p1..p8: Maria, Ion, Elena, Martin, Ana, Sergiu, Olga, Natalia; c1: Andrei."""
    return [
        # === Maria showcase ======================================================
        # --- Maria Rusu: cardiology history, caregiver Andrei --------------------
        _at(1, p1, "certificates", "illness_certificate", "Fitness certificate", "pdf",
            D(2026, 4, 2), TERRAMED, "Dr. Victor Moraru", "Family Medicine",
            data={"diagnosis": "Bronșită acută", "from": "28.03.2026", "to": "02.04.2026"}),
        SeedDocument(_id(2), p1, "prescriptions", "prescription",
                     "Amoxicillin prescription (self-scanned)", "photo", D(2026, 5, 11),
                     "General Medicine", None, "Dr. Andrei Rusu", letterhead=BOTANICA,
                     data={"diagnosis": "Sinuzită acută",
                           "medications": [("Amoxicilină 500 mg, capsule N20", "câte 1 capsulă de 3 ori pe zi, 7 zile"),
                                           ("Paracetamol 500 mg, comprimate N10", "la nevoie, maximum 4 pe zi")]}),
        _at(4, p1, "diagnoses", "diagnosis_record", "Cardiology diagnosis note", "pdf",
            D(2026, 3, 10), CARDIO, "Dr. Mihai Popa", "Cardiology",
            data={"body": ["Acuze: palpitații, dispnee la efort moderat.",
                           "Diagnostic: Cardiopatie ischemică. Angină pectorală stabilă, CF II.",
                           "Hipertensiune arterială gr. II, risc foarte înalt.",
                           "", "Recomandări: Bisoprolol 5 mg dimineața, Atorvastatină 20 mg seara,",
                           "control peste 3 luni cu profil lipidic și ECG."]}),
        _at(5, p1, "analyses", "blood_test", "Complete blood count", "pdf",
            D(2026, 6, 15), MEDPARK, "Dr. Ana Cojocaru", "Hematology",
            data={"abnormal": {"Hemoglobină": 116}}),
        _at(6, p1, "analyses", "ecg_report", "ECG report", "pdf",
            D(2026, 8, 21), CARDIO, "Dr. Mihai Popa", "Cardiology",
            data={"body": ["Ritm sinusal, FCC 72/min.", "Axa electrică a cordului deviată la stânga.",
                           "Semne de hipertrofie ventriculară stângă, stabile față de martie.",
                           "Modificări nespecifice ale repolarizării în V5-V6."]}),
        _at(7, p1, "other_med_info", "allergy_record", "Penicillin allergy record", "photo",
            D(2026, 7, 3), TERRAMED, "Dr. Victor Moraru", "Allergology", uploaded_by=c1,
            data={"body": ["Alergen: Penicilină (inclusiv Amoxicilină).",
                           "Reacție: urticarie generalizată, edem al buzelor (mai 2026).",
                           "Severitate: moderată. Test cutanat pozitiv.",
                           "", "Se vor evita antibioticele din grupa penicilinelor;",
                           "alternative: macrolide (Claritromicină)."]}),
        # --- Ion Popa: neurology and blood pressure; Maria is his caregiver -------
        SeedDocument(_id(3), p2, "analyses", "blood_test", "Blood test results (self-scanned)",
                     "pdf", D(2026, 5, 20), "Hematology", None, None,
                     data={"abnormal": {"Glucoză": 7.4, "VSH": 27}}),
        _at(8, p2, "diagnoses", "consultation_report", "Neurology consultation", "pdf",
            D(2026, 2, 18), MOSNEAGA, "Dr. Sergiu Lungu", "Neurology",
            data={"body": ["Acuze: amețeli, cefalee occipitală, instabilitate la mers.",
                           "Examen neurologic: fără deficit motor focal.",
                           "Concluzie: Encefalopatie discirculatorie gr. I pe fond de HTA.",
                           "", "Recomandări: control TA, Betahistină 24 mg de 2 ori pe zi, 1 lună."]}),
        SeedDocument(_id(9), p2, "certificates", "health_certificate", "Health certificate",
                     "pdf", D(2026, 4, 9), "Family Medicine", None, "Dr. Victor Moraru",
                     letterhead=BOTANICA,
                     data={"body": ["Examinat la data de mai sus.",
                                    "Starea sănătății: satisfăcătoare pentru vârstă.",
                                    "Boli cronice: hipertensiune arterială, controlată."]}),
        SeedDocument(_id(10), p2, "prescriptions", "medication_record", "Blood pressure medication",
                     "pdf", D(2026, 6, 1), "Cardiology", None, "Dr. Mihai Popa", letterhead=CARDIO,
                     data={"body": ["Tratament permanent:",
                                    "Amlodipină 10 mg — 1 comprimat dimineața.",
                                    "Indapamidă 1,5 mg — 1 comprimat dimineața.",
                                    "Valsartan 160 mg — 1 comprimat seara.",
                                    "", "Ținta TA: sub 140/90 mmHg. Control peste 3 luni."]}),
        SeedDocument(_id(11), p2, "analyses", "urinalysis", "Urinalysis (uploaded by Maria)",
                     "photo", D(2026, 9, 12), "Nephrology", None, None, uploaded_by=p1,
                     data={"abnormal": {"Proteine": 0.3}}),
        _at(12, p2, "other_med_info", "discharge_summary", "Hospital discharge summary", "pdf",
            D(2026, 2, 25), MOSNEAGA, "Dr. Sergiu Lungu", "Neurology",
            data={"body": ["Internat: 18.02.2026   Externat: 25.02.2026",
                           "Diagnostic: Encefalopatie discirculatorie gr. I. HTA gr. II.",
                           "Tratament: Betahistină, Amlodipină, regim hiposodat.",
                           "Starea la externare: ameliorată.",
                           "", "Recomandări: control la neurolog peste 1 lună."]}),
        # --- Elena Ciobanu: thyroid; Maria sees only her analyses ------------------
        _at(13, p3, "analyses", "biochemistry_report", "Biochemistry panel", "pdf",
            D(2026, 5, 7), MEDPARK, None, "Endocrinology",
            data={"abnormal": {"Colesterol total": 5.9}}),
        SeedDocument(_id(14), p3, "prescriptions", "prescription", "Thyroid medication prescription",
                     "photo", D(2026, 5, 9), "Endocrinology", None, "Dr. Irina Ursu",
                     letterhead=ENDO,
                     data={"diagnosis": "Hipotiroidie subclinică",
                           "medications": [("L-tiroxină 25 mcg, comprimate N50", "câte 1 comprimat dimineața pe nemâncate")]}),
        # --- Martin Rusu: Maria's relative ----------------------------------------
        _at(15, p4, "diagnoses", "diagnosis_record", "Hypertension diagnosis", "pdf",
            D(2026, 1, 22), CARDIO, "Dr. Mihai Popa", "Cardiology",
            data={"body": ["Valori TA repetat 160/95 mmHg.",
                           "Diagnostic: Hipertensiune arterială gr. II, risc înalt.",
                           "", "Tratament: Perindopril 5 mg dimineața; dietă hiposodată."]}),
        _at(16, p4, "analyses", "ecg_report", "ECG report", "pdf",
            D(2026, 10, 4), BALTI, None, "Cardiology",
            data={"body": ["Ritm sinusal, FCC 68/min.", "Axa electrică normală.",
                           "Fără modificări ischemice acute."]}),

        # === More for Maria and Elena =============================================
        _at(17, p1, "analyses", "biochemistry_report", "Profil lipidic — septembrie", "pdf",
            D(2026, 9, 14), VITALAB, "Dr. Irina Cojocaru", "Medicina de laborator",
            data={"abnormal": {"Colesterol total": 6.4, "LDL-colesterol": 4.1}}),
        SeedDocument(_id(18), p1, "prescriptions", "medication_record", "Bon farmacie — Amoxicilină",
                     "photo", D(2026, 5, 11), None, FARMACIA[0], "Dr. Andrei Rusu",
                     letterhead=FARMACIA, template="receipt",
                     data={"items": [("Amoxicilină 500 mg N20", 1, 64.90), ("Paracetamol 500 mg N10", 1, 12.50)],
                           "compensation": 0.0}),
        _at(19, p3, "certificates", "vaccination_certificate", "Certificat de vaccinare", "pdf",
            D(2026, 10, 5), TERRAMED, "Dr. Victor Moraru", "Medicina de familie",
            data={"vaccines": [("Gripal (tetravalent)", "05.10.2026", "FL2611"),
                               ("Td (difterie-tetanos)", "14.03.2025", "TD0425"),
                               ("Hepatita B, doza 3", "02.09.2024", "HB3091")]}),
        _at(20, p3, "diagnoses", "consultation_report", "Consultație endocrinolog", "pdf",
            D(2026, 7, 22), ENDO, "Dr. Irina Ursu", "Endocrinologie",
            data={"body": ["Motivul adresării: control după 2 luni de tratament.",
                           "TSH 3,1 mUI/L (normalizat), FT4 în limitele normei.",
                           "Concluzie: Hipotiroidie subclinică, compensată.",
                           "", "Recomandări: L-tiroxină 25 mcg în continuare, control TSH peste 6 luni."]}),

        # === Ana Lungu: the OCR demo patient ======================================
        _at(21, p5, "analyses", "blood_test", "Hemoleucogramă — august", "pdf",
            D(2026, 8, 12), VITALAB, "Dr. Irina Cojocaru", "Medicina de laborator"),
        _at(22, p5, "prescriptions", "prescription", "Rețetă — tratament hipertensiune", "photo",
            D(2026, 8, 15), BOTANICA, "Dr. Victor Moraru", "Medic de familie",
            data={"diagnosis": "Hipertensiune arterială gr. I",
                  "medications": [("Lisinopril 10 mg, comprimate N30", "câte 1 comprimat dimineața, 30 de zile")]}),
        SeedDocument(_id(23), p5, "prescriptions", "medication_record", "Bon farmacie — Lisinopril",
                     "photo", D(2026, 8, 15), None, FARMACIA[0], "Dr. Victor Moraru",
                     letterhead=FARMACIA, template="receipt",
                     data={"items": [("Lisinopril 10 mg N30", 1, 48.20), ("Magne B6 N50", 1, 115.00)],
                           "compensation": 0.5}),
        _at(24, p5, "certificates", "medical_examination_certificate", "Certificat medical pentru angajare",
            "pdf", D(2026, 1, 15), TERRAMED, "Dr. Victor Moraru", "Medicina de familie",
            data={"purpose": "Pentru prezentare la locul de muncă",
                  "body": ["Examinată clinic și paraclinic.", "Nu prezintă contraindicații medicale.",
                           "Aptă pentru activitate profesională în birou."]}),
        # === Sergiu Ceban =========================================================
        _at(25, p6, "diagnoses", "diagnosis_record", "Fișă de diagnostic — gastroenterologie", "pdf",
            D(2026, 9, 3), BALTI, "Dr. Nicolae Ursu", "Gastroenterologie",
            data={"body": ["Acuze: dureri epigastrice, pirozis.",
                           "Endoscopie: gastrită antrală eritematoasă. Test H. pylori pozitiv.",
                           "Diagnostic: Gastrită cronică asociată H. pylori.",
                           "", "Tratament de eradicare 14 zile; control peste 6 săptămâni."]}),
        _at(26, p6, "analyses", "biochemistry_report", "Analize biochimice (scanat)", "scan",
            D(2026, 9, 1), VITALAB, "Dr. Irina Cojocaru", "Medicina de laborator",
            data={"abnormal": {"ALT": 58, "AST": 47}}),
        _at(27, p6, "other_med_info", "referral", "Bilet de trimitere la cardiolog", "pdf",
            D(2026, 9, 3), BALTI, "Dr. Nicolae Ursu", "Gastroenterologie",
            data={"body": ["Se trimite la: consultația medicului cardiolog.",
                           "Motivul: tensiune arterială crescută la ultimele 3 vizite (150/95 mmHg).",
                           "Investigații anexate: ECG, profil lipidic."]}),
        _at(28, p6, "prescriptions", "prescription", "Rețetă — eradicare H. pylori", "photo",
            D(2026, 9, 3), BALTI, "Dr. Nicolae Ursu", "Gastroenterologie",
            data={"diagnosis": "Gastrită cronică H. pylori pozitivă",
                  "medications": [("Omeprazol 20 mg, capsule N28", "câte 1 capsulă de 2 ori pe zi, 14 zile"),
                                  ("Amoxicilină 1000 mg, comprimate N28", "câte 1 comprimat de 2 ori pe zi, 14 zile"),
                                  ("Claritromicină 500 mg, comprimate N28", "câte 1 comprimat de 2 ori pe zi, 14 zile")]}),
        # === Ольга Петрова: Russian-language documents ============================
        _at(29, p7, "analyses", "blood_test", "Общий анализ крови", "pdf",
            D(2026, 10, 10), LAB_RU, "Др. Сергей Иванов", "Лабораторная диагностика", lang="ru",
            data={"abnormal": {"Лейкоциты": 10.6, "СОЭ": 24}}),
        _at(30, p7, "certificates", "medical_examination_certificate", "Медицинская справка (фото)",
            "photo", D(2026, 11, 25), POLI_RU, "Др. Сергей Иванов", "Терапевт", lang="ru",
            data={"purpose": "для предъявления по месту работы",
                  "body": ["Диагноз: ОРВИ, лёгкое течение.",
                           "Освобождена от работы с 20.11.2026 по 25.11.2026.",
                           "К работе приступить 26.11.2026."]}),
        _at(31, p7, "prescriptions", "prescription", "Рецепт (фото)", "photo",
            D(2026, 10, 12), POLI_RU, "Др. Сергей Иванов", "Терапевт", lang="ru",
            data={"diagnosis": "Острый бронхит",
                  "medications": [("Азитромицин 500 мг, таблетки N3", "по 1 таблетке в день, 3 дня"),
                                  ("Амброксол 30 мг, таблетки N20", "по 1 таблетке 3 раза в день")]}),
        # === Natalia Grosu ========================================================
        _at(32, p8, "analyses", "ultrasound_report", "Ecografie abdominală", "pdf",
            D(2026, 6, 30), SCM3, "Dr. Elena Vrabie", "Imagistică medicală",
            data={"body": ["Ficatul: dimensiuni normale, structură omogenă.",
                           "Colecist: fără calculi. Pancreas: vizualizat parțial, fără modificări.",
                           "Rinichii: dimensiuni și ecostructură normale.",
                           "Concluzie: fără modificări patologice ecografice."]}),
        _at(33, p8, "certificates", "vaccination_certificate", "Certificat de vaccinare", "pdf",
            D(2026, 3, 3), TERRAMED, "Dr. Victor Moraru", "Medicina de familie",
            data={"vaccines": [("ROR (rujeolă-oreion-rubeolă)", "03.03.2026", "MMR2603"),
                               ("Gripal (tetravalent)", "12.10.2025", "FL2510")]}),
        _at(34, p8, "other_med_info", "discharge_summary", "Extras de externare — apendicectomie", "pdf",
            D(2026, 7, 4), SCM3, "Dr. Andrei Lupu", "Chirurgie generală",
            data={"body": ["Internată: 30.06.2026   Externată: 04.07.2026",
                           "Diagnostic: Apendicită acută flegmonoasă.",
                           "Intervenție: apendicectomie laparoscopică, 01.07.2026.",
                           "Evoluție postoperatorie favorabilă.",
                           "", "Recomandări: evitarea efortului fizic 4 săptămâni, scoaterea firelor peste 7 zile."]}),

        # === Fill the gaps: every patient has something in every tab ==============
        # --- Elena -----------------------------------------------------------------
        _at(35, p3, "other_med_info", "referral", "Bilet de trimitere la endocrinolog", "pdf",
            D(2026, 4, 28), BOTANICA, "Dr. Victor Moraru", "Medicina de familie",
            data={"body": ["Se trimite la: consultația medicului endocrinolog.",
                           "Motivul: oboseală, creștere în greutate, TSH 6,2 mUI/L.",
                           "Investigații anexate: analize biochimice din 07.05.2026."]}),
        # --- Martin ----------------------------------------------------------------
        _at(36, p4, "prescriptions", "prescription", "Rețetă — Perindopril", "photo",
            D(2026, 1, 22), CARDIO, "Dr. Mihai Popa", "Cardiology",
            data={"diagnosis": "Hipertensiune arterială gr. II",
                  "medications": [("Perindopril 5 mg, comprimate N30", "câte 1 comprimat dimineața, 30 de zile"),
                                  ("Indapamidă 1,5 mg, comprimate N30", "câte 1 comprimat dimineața")]}),
        SeedDocument(_id(37), p4, "prescriptions", "medication_record", "Bon farmacie — Perindopril",
                     "photo", D(2026, 1, 23), None, FARMACIA[0], "Dr. Mihai Popa",
                     letterhead=FARMACIA, template="receipt",
                     data={"items": [("Perindopril 5 mg N30", 1, 72.40), ("Indapamidă 1,5 mg N30", 1, 39.90)],
                           "compensation": 0.5}),
        _at(38, p4, "certificates", "health_certificate", "Certificat de sănătate", "pdf",
            D(2026, 2, 10), BALTI, "Dr. Nicolae Ursu", "Medicina de familie",
            data={"purpose": "Pentru permisul de conducere",
                  "body": ["Examinat clinic la data de mai sus.",
                           "Tensiunea arterială controlată sub tratament (135/85 mmHg).",
                           "Apt pentru conducerea autovehiculelor, categoria B."]}),
        _at(39, p4, "other_med_info", "discharge_summary", "Extras de externare — criză hipertensivă", "scan",
            D(2025, 12, 18), BALTI, "Dr. Nicolae Ursu", "Cardiology",
            data={"body": ["Internat: 14.12.2025   Externat: 18.12.2025",
                           "Diagnostic: Criză hipertensivă necomplicată. HTA gr. II.",
                           "Tratament: Perindopril, Indapamidă, regim hiposodat.",
                           "La externare: TA 140/85 mmHg.",
                           "", "Recomandări: control la cardiolog în ianuarie 2026."]}),
        # --- Ana -------------------------------------------------------------------
        _at(40, p5, "diagnoses", "consultation_report", "Consultație — medic de familie", "pdf",
            D(2026, 8, 15), BOTANICA, "Dr. Victor Moraru", "Medic de familie",
            data={"body": ["Acuze: cefalee occipitală, valori TA până la 150/95 mmHg.",
                           "Hemoleucograma din 12.08.2026 în limitele normei.",
                           "Concluzie: Hipertensiune arterială gr. I, debut.",
                           "", "Recomandări: Lisinopril 10 mg, jurnal al tensiunii, control peste 1 lună."]}),
        _at(41, p5, "other_med_info", "allergy_record", "Fișă de alergii — polen", "pdf",
            D(2026, 5, 6), TERRAMED, "Dr. Victor Moraru", "Alergologie",
            data={"body": ["Alergen: polen de ambrozie (sezonier, august–septembrie).",
                           "Reacție: rinită și conjunctivită alergică.",
                           "Severitate: ușoară. Fără alergii medicamentoase cunoscute.",
                           "", "Tratament la nevoie: Cetirizină 10 mg seara."]}),
        # --- Sergiu ----------------------------------------------------------------
        _at(42, p6, "certificates", "illness_certificate", "Certificat de concediu medical", "pdf",
            D(2026, 9, 8), BALTI, "Dr. Nicolae Ursu", "Gastroenterologie",
            data={"diagnosis": "Gastrită cronică acutizată", "from": "03.09.2026", "to": "08.09.2026"}),
        # --- Olga ------------------------------------------------------------------
        _at(43, p7, "diagnoses", "consultation_report", "Consultație pneumolog", "pdf",
            D(2026, 10, 20), SCM3, "Dr. Elena Vrabie", "Pneumologie",
            data={"body": ["Acuze: tuse persistentă după bronșită acută.",
                           "Auscultație: respirație aspră, fără raluri.",
                           "Radiografie toracică: fără infiltrate.",
                           "", "Concluzie: tuse postinfecțioasă. Inhalații, control la nevoie."]}),
        _at(44, p7, "other_med_info", "immunization_record", "Fișă de imunizări", "pdf",
            D(2026, 10, 1), POLI_RU, "Др. Сергей Иванов", "Терапевт",
            data={"body": ["Gripal (tetravalent) — 01.10.2026, lot FL2610.",
                           "Td (difterie-tetanos) — 15.02.2022, lot TD0222.",
                           "Hepatita B — schemă completă (2019)."]}),
        # --- Natalia ---------------------------------------------------------------
        _at(45, p8, "prescriptions", "prescription", "Rețetă — după apendicectomie", "photo",
            D(2026, 7, 4), SCM3, "Dr. Andrei Lupu", "Chirurgie generală",
            data={"diagnosis": "Stare după apendicectomie laparoscopică",
                  "medications": [("Ibuprofen 400 mg, comprimate N20", "câte 1 comprimat la 8 ore, la nevoie, 5 zile"),
                                  ("Omeprazol 20 mg, capsule N14", "câte 1 capsulă dimineața, 7 zile")]}),
        _at(46, p8, "diagnoses", "consultation_report", "Consultație chirurg — control", "pdf",
            D(2026, 7, 11), SCM3, "Dr. Andrei Lupu", "Chirurgie generală",
            data={"body": ["Control la 10 zile după apendicectomie laparoscopică.",
                           "Plăgi postoperatorii cicatrizate, fără semne de inflamație.",
                           "Firele au fost înlăturate.",
                           "", "Concluzie: evoluție favorabilă. Revenire la activitate peste 2 săptămâni."]}),
    ]
