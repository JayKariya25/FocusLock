"""Replace the daily auto-start with an optional start time set per day.

- settings.auto_start_time is dropped (and any pending change to it).
- study_days.auto_start_at becomes the nullable scheduled_start_at; it is cleared on days
  that haven't started, so nothing starts on its own after the upgrade.
- planned_starts holds a start time set for tomorrow before tomorrow's row exists.
- start_source gains SCHEDULED (AUTO stays for days that were auto-started before).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # PostgreSQL 12+ allows this inside the migration's transaction (the value isn't used here).
    op.execute("ALTER TYPE start_source ADD VALUE IF NOT EXISTS 'SCHEDULED'")

    op.alter_column('study_days', 'auto_start_at', new_column_name='scheduled_start_at',
                    nullable=True)
    op.execute("UPDATE study_days SET scheduled_start_at = NULL WHERE status = 'PENDING'")

    op.execute("DELETE FROM pending_settings WHERE field = 'auto_start_time'")
    op.drop_column('settings', 'auto_start_time')

    op.create_table('planned_starts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('study_date', sa.Date(), nullable=False),
    sa.Column('start_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_planned_starts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_planned_starts')),
    sa.UniqueConstraint('user_id', 'study_date', name=op.f('uq_planned_starts_user_id_study_date'))
    )


def downgrade() -> None:
    op.drop_table('planned_starts')
    op.add_column('settings', sa.Column('auto_start_time', sa.Time(), server_default='08:00',
                                        nullable=False))
    # Days without a start time get the old 08:00 default (3 h after a 05:00 reset).
    op.execute("UPDATE study_days SET scheduled_start_at = starts_at + interval '3 hours' "
               "WHERE scheduled_start_at IS NULL")
    op.alter_column('study_days', 'scheduled_start_at', new_column_name='auto_start_at',
                    nullable=False)
    # An enum value can't be dropped; scheduled starts read as auto-starts in the old schema.
    op.execute("UPDATE study_days SET start_source = 'AUTO' WHERE start_source = 'SCHEDULED'")
