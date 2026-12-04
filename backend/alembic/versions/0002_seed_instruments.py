"""seed playback instrument catalogue

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (slug, name, family, General MIDI program)
INSTRUMENTS = [
    ("grand-piano", "Grand Piano", "keyboard", 0),
    ("electric-piano", "Electric Piano", "keyboard", 4),
    ("acoustic-guitar", "Acoustic Guitar", "guitar", 24),
    ("electric-guitar", "Electric Guitar", "guitar", 27),
    ("bass", "Bass", "bass", 33),
    ("strings", "Strings", "strings", 48),
    ("synthesiser", "Synthesiser", "synth", 81),
]


def upgrade() -> None:
    instruments = sa.table(
        "instruments",
        sa.column("id", sa.Uuid),
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("family", sa.String),
        sa.column("gm_program", sa.SmallInteger),
    )
    op.bulk_insert(
        instruments,
        [
            {"id": uuid.uuid4(), "slug": s, "name": n, "family": f, "gm_program": p}
            for s, n, f, p in INSTRUMENTS
        ],
    )


def downgrade() -> None:
    slugs = ", ".join(f"'{s}'" for s, *_ in INSTRUMENTS)
    op.execute(f"DELETE FROM instruments WHERE slug IN ({slugs})")  # noqa: S608
