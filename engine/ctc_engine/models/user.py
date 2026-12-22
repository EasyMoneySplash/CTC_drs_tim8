"""Shared account persistence model."""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from ctc_engine.database import Base


class UserRole(StrEnum):
    ANGLER = "angler"
    AUTHOR = "author"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("email = lower(btrim(email))", name="ck_users_email_normalized"),
        CheckConstraint("role IN ('angler', 'author', 'admin')", name="ck_users_role"),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(Text, deferred=True)
    date_of_birth: Mapped[date]
    gender: Mapped[str] = mapped_column(String(32))
    country: Mapped[str] = mapped_column(String(100))
    street: Mapped[str] = mapped_column(String(200))
    street_number: Mapped[str] = mapped_column(String(32))
    profile_image_key: Mapped[str | None] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(16), server_default=text("'angler'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
