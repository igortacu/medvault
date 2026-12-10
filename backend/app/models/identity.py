"""user_identities (migration 0017): accounts at external identity providers (OK.ru)."""
import datetime
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class UserIdentity(Base):
    __tablename__ = "user_identities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("medvault.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # The provider's stable user id (OK uid). No tokens or profile data are stored.
    provider_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    linked_at: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        CheckConstraint(
            "provider ~ '^[a-z][a-z0-9_]{1,31}$'", name="user_identities_provider_format"
        ),
        UniqueConstraint("provider", "provider_subject", name="user_identities_subject_unique"),
        UniqueConstraint("user_id", "provider", name="user_identities_one_per_provider"),
    )
