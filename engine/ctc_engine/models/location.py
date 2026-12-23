"""Fishing locations published by verified authors."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from ctc_engine.database import Base
from ctc_engine.models.user import User


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_locations_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_locations_longitude"),
        CheckConstraint("btrim(name) <> ''", name="ck_locations_name"),
        CheckConstraint("cardinality(target_fish) > 0", name="ck_locations_fish"),
        CheckConstraint("duration_minutes > 0", name="ck_locations_duration"),
        CheckConstraint("angler_count > 0", name="ck_locations_anglers"),
        CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')", name="ck_locations_difficulty"
        ),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    latitude: Mapped[float]
    longitude: Mapped[float]
    water_type: Mapped[str] = mapped_column(String(60))
    target_fish: Mapped[list[str]] = mapped_column(ARRAY(String(80)))
    season: Mapped[str] = mapped_column(String(100))
    time_of_day: Mapped[str] = mapped_column(String(100))
    duration_minutes: Mapped[int]
    difficulty: Mapped[str] = mapped_column(String(16))
    angler_count: Mapped[int]
    equipment: Mapped[str] = mapped_column(Text)
    bait: Mapped[str] = mapped_column(Text)
    technique: Mapped[str] = mapped_column(Text)
    image_key: Mapped[str | None] = mapped_column(String(512))
    image_data: Mapped[bytes | None] = mapped_column(deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(16))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(80)), server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
