"""Initial schema: accounts, devices, settings (+ pending), rules, study days/minutes,
tasks, OTPs, unlock/call events, emergency contacts.

Revision ID: 0001
Revises: 
Create Date: 2026-12-11 22:46:48.461037
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('username', name=op.f('uq_users_username'))
    )
    op.create_table('activity_rules',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('APP', 'DOMAIN', name='rule_kind'), nullable=False),
    sa.Column('action', sa.Enum('ALLOW', 'BLOCK', name='rule_action'), nullable=False),
    sa.Column('pattern', sa.String(length=255), nullable=False),
    sa.Column('active_from', sa.Date(), nullable=False),
    sa.Column('active_until', sa.Date(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_activity_rules_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_activity_rules')),
    sa.UniqueConstraint('user_id', 'kind', 'action', 'pattern', name=op.f('uq_activity_rules_user_id_kind_action_pattern'))
    )
    op.create_index(op.f('ix_activity_rules_user_id'), 'activity_rules', ['user_id'], unique=False)
    op.create_table('devices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('MAC_AGENT', 'ANDROID', name='device_kind'), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_devices_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_devices'))
    )
    op.create_index(op.f('ix_devices_user_id'), 'devices', ['user_id'], unique=False)
    op.create_table('emergency_contacts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('phone_e164', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("phone_e164 ~ '^\\+[1-9][0-9]{6,14}$'", name=op.f('ck_emergency_contacts_phone_is_e164')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_emergency_contacts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_emergency_contacts')),
    sa.UniqueConstraint('user_id', 'phone_e164', name=op.f('uq_emergency_contacts_user_id_phone_e164'))
    )
    op.create_index(op.f('ix_emergency_contacts_user_id'), 'emergency_contacts', ['user_id'], unique=False)
    op.create_table('otps',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('code_hmac', sa.String(length=64), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('attempts', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('invalidated_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('char_length(reason) >= 20', name=op.f('ck_otps_reason_min_length')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_otps_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_otps'))
    )
    op.create_index(op.f('ix_otps_user_id'), 'otps', ['user_id'], unique=False)
    op.create_table('pending_settings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('field', sa.String(length=64), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('effective_date', sa.Date(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_pending_settings_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_pending_settings')),
    sa.UniqueConstraint('user_id', 'field', name=op.f('uq_pending_settings_user_id_field'))
    )
    op.create_table('settings',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('config_version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('timezone', sa.String(length=64), server_default='Asia/Kolkata', nullable=False),
    sa.Column('day_reset_time', sa.Time(), server_default='05:00', nullable=False),
    sa.Column('auto_start_time', sa.Time(), server_default='08:00', nullable=False),
    sa.Column('late_heartbeat_grace_minutes', sa.Integer(), server_default='15', nullable=False),
    sa.Column('daily_target_minutes', sa.Integer(), server_default='420', nullable=False),
    sa.Column('max_required_minutes', sa.Integer(), server_default='600', nullable=False),
    sa.Column('emergency_unlock_minutes', sa.Integer(), server_default='30', nullable=False),
    sa.Column('otp_ttl_seconds', sa.Integer(), server_default='300', nullable=False),
    sa.Column('otp_max_attempts', sa.Integer(), server_default='5', nullable=False),
    sa.Column('otp_max_per_hour', sa.Integer(), server_default='3', nullable=False),
    sa.Column('failsafe_minutes', sa.Integer(), server_default='180', nullable=False),
    sa.Column('face_sample_seconds', sa.Integer(), server_default='8', nullable=False),
    sa.Column('face_presence_ratio', sa.Double(), server_default='0.7', nullable=False),
    sa.Column('face_grace_seconds', sa.Integer(), server_default='120', nullable=False),
    sa.Column('repeat_call_window_seconds', sa.Integer(), server_default='180', nullable=False),
    sa.Column('repeat_call_threshold', sa.Integer(), server_default='2', nullable=False),
    sa.Column('payment_app_package', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('daily_target_minutes <= max_required_minutes', name=op.f('ck_settings_target_within_cap')),
    sa.CheckConstraint('face_presence_ratio > 0 AND face_presence_ratio <= 1', name=op.f('ck_settings_face_ratio_range')),
    sa.CheckConstraint('failsafe_minutes BETWEEN 120 AND 180', name=op.f('ck_settings_failsafe_range')),
    sa.CheckConstraint('late_heartbeat_grace_minutes BETWEEN 0 AND 60', name=op.f('ck_settings_late_grace_range')),
    sa.CheckConstraint('repeat_call_threshold BETWEEN 2 AND 3', name=op.f('ck_settings_repeat_threshold_range')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_settings_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_settings'))
    )
    op.create_table('study_days',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('study_date', sa.Date(), nullable=False),
    sa.Column('status', sa.Enum('PENDING', 'ACTIVE', 'MET', 'MISSED', name='day_status'), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('auto_start_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('target_minutes', sa.Integer(), nullable=False),
    sa.Column('carried_debt_minutes', sa.Integer(), nullable=False),
    sa.Column('debt_required_minutes', sa.Integer(), nullable=False),
    sa.Column('written_off_minutes', sa.Integer(), nullable=False),
    sa.Column('required_minutes', sa.Integer(), nullable=False),
    sa.Column('verified_minutes', sa.Integer(), server_default='0', nullable=False),
    sa.Column('debt_out_minutes', sa.Integer(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('start_source', sa.Enum('MANUAL', 'AUTO', name='start_source'), nullable=True),
    sa.Column('met_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('ends_at > starts_at', name=op.f('ck_study_days_positive_length')),
    sa.CheckConstraint('required_minutes = target_minutes + debt_required_minutes', name=op.f('ck_study_days_required_is_sum')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_study_days_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_days')),
    sa.UniqueConstraint('user_id', 'study_date', name=op.f('uq_study_days_user_id_study_date'))
    )
    op.create_table('call_events',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('device_id', sa.Integer(), nullable=True),
    sa.Column('contact_id', sa.Integer(), nullable=True),
    sa.Column('phone_number', sa.String(length=32), nullable=True),
    sa.Column('direction', sa.Enum('INCOMING', 'OUTGOING', name='call_direction'), nullable=False),
    sa.Column('outcome', sa.Enum('REJECTED', 'RANG_THROUGH', 'EMERGENCY_SERVICE', 'ALLOWED_UNLOCKED', name='call_outcome'), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('client_event_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['contact_id'], ['emergency_contacts.id'], name=op.f('fk_call_events_contact_id_emergency_contacts'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_call_events_device_id_devices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_call_events_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_call_events')),
    sa.UniqueConstraint('user_id', 'client_event_id', name=op.f('uq_call_events_user_id_client_event_id'))
    )
    op.create_index(op.f('ix_call_events_user_id'), 'call_events', ['user_id'], unique=False)
    op.create_table('pairing_codes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('code_hmac', sa.String(length=64), nullable=False),
    # device_kind is already created with the devices table
    sa.Column('device_kind', postgresql.ENUM('MAC_AGENT', 'ANDROID', name='device_kind', create_type=False), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('used_by_device_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['used_by_device_id'], ['devices.id'], name=op.f('fk_pairing_codes_used_by_device_id_devices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_pairing_codes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_pairing_codes')),
    sa.UniqueConstraint('code_hmac', name=op.f('uq_pairing_codes_code_hmac'))
    )
    op.create_index(op.f('ix_pairing_codes_user_id'), 'pairing_codes', ['user_id'], unique=False)
    op.create_table('study_minutes',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('device_id', sa.Integer(), nullable=True),
    sa.Column('study_day_id', sa.Integer(), nullable=False),
    sa.Column('minute_ts', sa.DateTime(timezone=True), nullable=False),
    sa.Column('app_bundle_id', sa.String(length=255), nullable=True),
    sa.Column('app_name', sa.String(length=255), nullable=True),
    sa.Column('domain', sa.String(length=255), nullable=True),
    sa.Column('face_ratio', sa.SmallInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('face_ratio BETWEEN 0 AND 100', name=op.f('ck_study_minutes_face_ratio_percent')),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_study_minutes_device_id_devices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['study_day_id'], ['study_days.id'], name=op.f('fk_study_minutes_study_day_id_study_days'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_study_minutes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_minutes')),
    sa.UniqueConstraint('user_id', 'minute_ts', name=op.f('uq_study_minutes_user_id_minute_ts'))
    )
    op.create_index(op.f('ix_study_minutes_study_day_id'), 'study_minutes', ['study_day_id'], unique=False)
    op.create_table('tasks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('study_day_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('done', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('position', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['study_day_id'], ['study_days.id'], name=op.f('fk_tasks_study_day_id_study_days'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tasks'))
    )
    op.create_index(op.f('ix_tasks_study_day_id'), 'tasks', ['study_day_id'], unique=False)
    op.create_table('unlock_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('study_day_id', sa.Integer(), nullable=True),
    sa.Column('device_id', sa.Integer(), nullable=True),
    sa.Column('type', sa.Enum('TARGET_MET', 'EMERGENCY', 'FAILSAFE', name='unlock_type'), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('otp_id', sa.Integer(), nullable=True),
    sa.Column('client_event_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['device_id'], ['devices.id'], name=op.f('fk_unlock_events_device_id_devices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['otp_id'], ['otps.id'], name=op.f('fk_unlock_events_otp_id_otps'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['study_day_id'], ['study_days.id'], name=op.f('fk_unlock_events_study_day_id_study_days'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_unlock_events_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_unlock_events')),
    sa.UniqueConstraint('user_id', 'client_event_id', name=op.f('uq_unlock_events_user_id_client_event_id'))
    )
    op.create_index(op.f('ix_unlock_events_user_id'), 'unlock_events', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_unlock_events_user_id'), table_name='unlock_events')
    op.drop_table('unlock_events')
    op.drop_index(op.f('ix_tasks_study_day_id'), table_name='tasks')
    op.drop_table('tasks')
    op.drop_index(op.f('ix_study_minutes_study_day_id'), table_name='study_minutes')
    op.drop_table('study_minutes')
    op.drop_index(op.f('ix_pairing_codes_user_id'), table_name='pairing_codes')
    op.drop_table('pairing_codes')
    op.drop_index(op.f('ix_call_events_user_id'), table_name='call_events')
    op.drop_table('call_events')
    op.drop_table('study_days')
    op.drop_table('settings')
    op.drop_table('pending_settings')
    op.drop_index(op.f('ix_otps_user_id'), table_name='otps')
    op.drop_table('otps')
    op.drop_index(op.f('ix_emergency_contacts_user_id'), table_name='emergency_contacts')
    op.drop_table('emergency_contacts')
    op.drop_index(op.f('ix_devices_user_id'), table_name='devices')
    op.drop_table('devices')
    op.drop_index(op.f('ix_activity_rules_user_id'), table_name='activity_rules')
    op.drop_table('activity_rules')
    op.drop_table('users')
    for enum_name in ('unlock_type', 'call_outcome', 'call_direction', 'start_source',
                      'day_status', 'device_kind', 'rule_action', 'rule_kind'):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
