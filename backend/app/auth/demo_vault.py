"""Starter documents for accounts created with "Sign up with OK" (demo only).

DEMO_STARTER_DOCUMENTS=true gives each such account the synthetic vault from
db/starter_documents.py right after sign-up: every original is rendered with the
new account's name and birth date, stored in MinIO under the account's own vault
prefix, and saved as a document row under the account's RLS context, exactly like
an upload. Off by default and refused when APP_ENV=production, so real accounts
never get invented medical records.
"""
import asyncio
import datetime
import hashlib
import io
import logging
import os

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from app.audit.logger import write_audit_log
from app.crypto import metadata as metadata_crypto
from app.database import get_session_factory
from app.models.document import Document
from app.storage.minio_client import get_minio_client

log = logging.getLogger("medvault.demo")

DOCUMENTS_BUCKET = os.getenv("MINIO_DOCUMENTS_BUCKET", "medvault-documents")
# A slow MinIO or renderer must not hold the sign-up response forever.
FILL_TIMEOUT_SECONDS = 30


def enabled() -> bool:
    production = os.getenv("APP_ENV", "production").lower() == "production"
    return not production and os.getenv("DEMO_STARTER_DOCUMENTS", "false").lower() == "true"


def _render(user_id: str, name: str, born: datetime.date):
    """Build and render the starter documents, and store their originals."""
    from db.starter_documents import starter_catalogue
    from db.synthetic_docs import Patient

    minio = get_minio_client()
    if not minio.bucket_exists(DOCUMENTS_BUCKET):
        minio.make_bucket(DOCUMENTS_BUCKET)
    stored = []
    for doc in starter_catalogue(user_id, datetime.date.today()):
        content = doc.render(Patient(name, born))
        key = f"vault/{user_id}/{doc.id.hex}.{doc.ext}"
        minio.put_object(DOCUMENTS_BUCKET, key, io.BytesIO(content), len(content),
                         content_type=doc.mime)
        stored.append((doc, key, content))
    return stored


async def _fill(user_id: str, first_name: str, last_name: str, born: datetime.date) -> int:
    stored = await run_in_threadpool(_render, user_id, f"{first_name} {last_name}", born)
    async with get_session_factory()() as db:
        await db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": user_id},
        )
        for doc, key, content in stored:
            title, key_version = metadata_crypto.encrypt(doc.title)
            db.add(Document(
                id=doc.id,
                patient_user_id=user_id,
                uploaded_by_user_id=user_id,
                category=doc.category,
                document_type=doc.document_type,
                title_ciphertext=title,
                metadata_key_version=key_version,
                document_date=doc.date,
                specialty=doc.specialty,
                issuer_name=doc.issuer,
                practitioner_name=doc.doctor,
                storage_bucket=DOCUMENTS_BUCKET,
                object_key=key,
                mime_type=doc.mime,
                size_bytes=len(content),
                sha256=hashlib.sha256(content).digest(),
            ))
        await write_audit_log(
            db,
            actor_user_id=user_id,
            subject_patient_id=user_id,
            action="demo.starter_documents",
            resource_type="user",
            resource_id=user_id,
            outcome="success",
            metadata={"count": len(stored)},
        )
        await db.commit()
    return len(stored)


async def fill_new_account(
    user_id: str, first_name: str, last_name: str, born: datetime.date
) -> int:
    """Give a new account its starter documents. Never fails the sign-up: on any
    error the account is simply left empty, and the reason is logged."""
    if not enabled():
        return 0
    try:
        return await asyncio.wait_for(
            _fill(user_id, first_name, last_name, born), FILL_TIMEOUT_SECONDS
        )
    except Exception:
        log.exception("Starter documents were not created")
        return 0
