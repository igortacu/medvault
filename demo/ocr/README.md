# OCR demo files

Synthetic documents (invented people, staff and values) to show **Scan a document**.
They belong to the seeded patient **Ana Lungu** (`+37369000004`, password `Parola123!`)
but are *not* in her vault yet, so scanning and saving them adds something new.

| File | What it is | What the scan shows |
|---|---|---|
| `01_hemoleucograma_scan.png` | Romanian blood test, clean scan | Type *Blood test*, date 18.11.2026, lab, doctor; a lab table with **Hemoglobină 109 g/L — Low**, **Leucocite 11.8 G/L — High**, **Glucoză 6.9 mmol/L — High** |
| `02_reteta_foto.jpg` | Romanian prescription, phone photo (tilted, shadow) | Type *Prescription*, date 20.11.2026, Dr. Victor Moraru; three medications listed |
| `03_spravka_ru_foto.jpg` | Russian medical certificate, phone photo | Cyrillic recognised; type *Medical examination certificate* (not the blood test it mentions), date 25.11.2026, Др. Сергей Иванов |
| `04_extras_externare_scan.pdf` | Bonus: discharge summary as an image-only scanned PDF | PDF pages rendered and OCR'd; filed under *Other medical information* |

Typical result: about 0.5 s per page, 91–96 % word confidence.

Regenerate them (from `backend/`, or inside the backend container):

```
python -m db.make_ocr_demo ../demo/ocr
```
