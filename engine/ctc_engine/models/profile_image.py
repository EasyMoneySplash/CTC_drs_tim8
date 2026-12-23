"""Profile image persistence model."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ctc_engine.database import Base


class ProfileImage(Base):
    __tablename__ = "user_profile_images"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="ck_user_profile_images_content_type",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 1048576 AND size_bytes = octet_length(data)",
            name="ck_user_profile_images_size",
        ),
        {"schema": "public"},
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "public.users.id",
            ondelete="CASCADE",
            name="fk_user_profile_images_user",
        ),
        primary_key=True,
    )
    content_type: Mapped[str] = mapped_column(String(32))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
