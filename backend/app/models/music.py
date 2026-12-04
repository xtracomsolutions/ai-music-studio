import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import SectionType, TrackRole, db_enum

if TYPE_CHECKING:
    from app.models.project import Project


class Instrument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Catalogue of playback instruments (seeded by migration)."""

    __tablename__ = "instruments"

    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    family: Mapped[str] = mapped_column(String(40))  # keyboard, guitar, bass, strings, synth
    gm_program: Mapped[int | None] = mapped_column(SmallInteger)  # General MIDI program 0-127
    sampler_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class MusicalTrack(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "musical_tracks"
    __table_args__ = (Index("ix_musical_tracks_project_position", "project_id", "position"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE")
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[TrackRole] = mapped_column(db_enum(TrackRole, "track_role"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    midi_channel: Mapped[int] = mapped_column(SmallInteger, default=0)
    volume: Mapped[float] = mapped_column(Float, default=0.8)
    pan: Mapped[float] = mapped_column(Float, default=0.0)
    is_muted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_solo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    clef: Mapped[str | None] = mapped_column(String(16))  # treble, bass, grand

    project: Mapped["Project"] = relationship(back_populates="tracks")
    notes: Mapped[list["MusicalNote"]] = relationship(
        back_populates="track", cascade="all, delete-orphan", order_by="MusicalNote.start_beat"
    )


class MusicalNote(UUIDPrimaryKeyMixin, Base):
    """One note in the shared internal representation (beats, not seconds)."""

    __tablename__ = "musical_notes"
    __table_args__ = (
        Index("ix_musical_notes_track_start", "track_id", "start_beat"),
        CheckConstraint("pitch >= 0 AND pitch <= 127", "pitch_range"),
        CheckConstraint("velocity >= 1 AND velocity <= 127", "velocity_range"),
        CheckConstraint("duration_beats > 0", "positive_duration"),
    )

    track_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("musical_tracks.id", ondelete="CASCADE")
    )
    pitch: Mapped[int] = mapped_column(SmallInteger)  # MIDI note number
    start_beat: Mapped[float] = mapped_column(Float)
    duration_beats: Mapped[float] = mapped_column(Float)
    velocity: Mapped[int] = mapped_column(SmallInteger, default=90)
    confidence: Mapped[float | None] = mapped_column(Float)
    spelling: Mapped[str | None] = mapped_column(String(8))  # preferred enharmonic, e.g. "Eb4"
    tie_to_next: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    track: Mapped[MusicalTrack] = relationship(back_populates="notes")


class SongSection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "song_sections"
    __table_args__ = (Index("ix_song_sections_project_position", "project_id", "position"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE")
    )
    section_type: Mapped[SectionType] = mapped_column(db_enum(SectionType, "section_type"))
    name: Mapped[str] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(Integer, default=0)
    start_beat: Mapped[float] = mapped_column(Float)
    end_beat: Mapped[float] = mapped_column(Float)
    repeat_count: Mapped[int] = mapped_column(SmallInteger, default=1)


class ChordProgression(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One chord event in a project's progression."""

    __tablename__ = "chord_progressions"
    __table_args__ = (Index("ix_chord_progressions_project_start", "project_id", "start_beat"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE")
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("song_sections.id", ondelete="SET NULL")
    )
    start_beat: Mapped[float] = mapped_column(Float)
    duration_beats: Mapped[float] = mapped_column(Float)
    symbol: Mapped[str] = mapped_column(String(24))  # e.g. "Cmaj7/E"
    root: Mapped[str] = mapped_column(String(4))
    quality: Mapped[str] = mapped_column(String(16))  # maj, min, 7, maj7, m7, sus4, dim, aug
    bass: Mapped[str | None] = mapped_column(String(4))
    confidence: Mapped[float | None] = mapped_column(Float)
    is_user_edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Lyric(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "lyrics"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("song_sections.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text)
    start_beat: Mapped[float | None] = mapped_column(Float)
    language: Mapped[str | None] = mapped_column(String(12))
    source: Mapped[str] = mapped_column(String(16), default="user")  # user | whisper
    # Lyrics are only stored when the user confirms they are permitted to.
    is_permitted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class SheetMusic(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rendered notation for a project version. MusicXML bytes live in object storage."""

    __tablename__ = "sheet_music"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_versions.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(24), default="score")  # score, piano, lead_sheet
    musicxml_storage_key: Mapped[str | None] = mapped_column(String(512))
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    layout: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)
