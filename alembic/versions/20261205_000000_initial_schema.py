"""Initial schema

Revision ID: 20261205_000000
Revises: 
Create Date: 2026-12-05 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, ENUM, JSONB

# revision identifiers, used by Alembic.
revision = '20261205_000000'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types explicitly first; the column types below use
    # create_type=False so reusing these objects in create_table does not
    # emit a second CREATE TYPE (DuplicateObjectError).
    user_role = ENUM('admin', 'user', name='user_role', create_type=False)
    user_role.create(op.get_bind(), checkfirst=True)
    
    session_role = ENUM('admin', 'user', name='session_role', create_type=False)
    session_role.create(op.get_bind(), checkfirst=True)
    
    request_status = ENUM(
        'PENDING', 'APPROVED', 'DENIED', 'DOWNLOADING', 'COMPLETED', 'FAILED',
        name='request_status', create_type=False
    )
    request_status.create(op.get_bind(), checkfirst=True)
    
    job_status = ENUM(
        'QUEUED', 'DOWNLOADING', 'VERIFYING', 'MOVING', 'COMPLETED', 'FAILED',
        name='job_status', create_type=False
    )
    job_status.create(op.get_bind(), checkfirst=True)
    
    job_source = ENUM('http', 'torrent', name='job_source', create_type=False)
    job_source.create(op.get_bind(), checkfirst=True)
    
    source_type = ENUM('http', 'torrent', name='source_type', create_type=False)
    source_type.create(op.get_bind(), checkfirst=True)
    
    source_health = ENUM('healthy', 'degraded', 'down', name='source_health', create_type=False)
    source_health.create(op.get_bind(), checkfirst=True)
    
    sync_type = ENUM('full', 'incremental', 'manual', 'event_driven', name='sync_type', create_type=False)
    sync_type.create(op.get_bind(), checkfirst=True)
    
    sync_status = ENUM('started', 'completed', 'failed', name='sync_status', create_type=False)
    sync_status.create(op.get_bind(), checkfirst=True)
    
    search_source = ENUM('playmatch', 'hasheous', name='search_source', create_type=False)
    search_source.create(op.get_bind(), checkfirst=True)
    
    notification_event = ENUM(
        'request_created', 'request_approved', 'request_denied',
        'download_started', 'download_completed', 'download_failed',
        'romm_sync_completed', 'romm_sync_failed',
        'source_health_degraded',
        name='notification_event', create_type=False
    )
    notification_event.create(op.get_bind(), checkfirst=True)
    
    notify_type = ENUM('info', 'success', 'warning', 'failure', name='notify_type', create_type=False)
    notify_type.create(op.get_bind(), checkfirst=True)
    
    notification_status = ENUM('pending', 'sent', 'failed', name='notification_status', create_type=False)
    notification_status.create(op.get_bind(), checkfirst=True)
    
    # Create users table
    op.create_table(
        'users',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('email', sa.String(255), nullable=False, unique=True, index=True),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('avatar_url', sa.Text, nullable=True),
        sa.Column('role', user_role, nullable=False, default='user'),
        sa.Column('oidc_subject', sa.String(255), nullable=True, unique=True, index=True),
        sa.Column('oidc_issuer', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean, nullable=False, default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    )
    
    # Create sessions table
    op.create_table(
        'sessions',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('role', session_role, nullable=False),
        sa.Column('ip_address', sa.String(45), nullable=False),
        sa.Column('user_agent', sa.Text, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_index('ix_sessions_user_expires', 'sessions', ['user_id', 'expires_at'])
    
    # Create romm_games table
    op.create_table(
        'romm_games',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False, index=True),
        sa.Column('console', sa.String(100), nullable=False, index=True),
        sa.Column('region', sa.String(50), nullable=True),
        sa.Column('developer', sa.String(255), nullable=True),
        sa.Column('publisher', sa.String(255), nullable=True),
        sa.Column('release_date', sa.String(50), nullable=True),
        sa.Column('genre', JSONB, nullable=False, default=list),
        sa.Column('players', sa.Integer, nullable=True),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('crc32', sa.String(8), nullable=True, index=True),
        sa.Column('md5', sa.String(32), nullable=True, index=True),
        sa.Column('sha1', sa.String(40), nullable=True, index=True),
        sa.Column('sha256', sa.String(64), nullable=True, unique=True, index=True),
        sa.Column('file_size', sa.Integer, nullable=False),
        sa.Column('file_path', sa.Text, nullable=False),
        sa.Column('media', JSONB, nullable=False, default=list),
        sa.Column('metadata_links', JSONB, nullable=False, default=dict),
        sa.Column('dat_name', sa.String(255), nullable=True),
        sa.Column('dat_source', sa.String(20), nullable=True),
        sa.Column('last_synced', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    op.create_index('ix_romm_games_console_name', 'romm_games', ['console', 'name'])
    op.create_index('ix_romm_games_hashes', 'romm_games', ['crc32', 'md5', 'sha1', 'sha256'])
    
    # Create download_sources table
    op.create_table(
        'download_sources',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('type', source_type, nullable=False),
        sa.Column('enabled', sa.Boolean, nullable=False, default=False),
        sa.Column('priority', sa.Integer, nullable=False, default=10),
        sa.Column('config', JSONB, nullable=False, default=dict),
        sa.Column('last_checked', sa.DateTime(timezone=True), nullable=True),
        sa.Column('health_status', source_health, nullable=False, default='healthy'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create download_requests table
    op.create_table(
        'download_requests',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('game_id', sa.String(64), sa.ForeignKey('romm_games.id'), nullable=True, index=True),
        sa.Column('game_name', sa.String(255), nullable=False),
        sa.Column('game_console', sa.String(100), nullable=False),
        sa.Column('game_hashes', JSONB, nullable=False, default=dict),
        sa.Column('source_id', sa.String(64), sa.ForeignKey('download_sources.id'), nullable=True),
        sa.Column('source_url', sa.Text, nullable=True),
        sa.Column('status', request_status, nullable=False, default='PENDING', index=True),
        sa.Column('priority', sa.Integer, nullable=False, default=5),
        sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('celery_task_id', sa.String(64), nullable=True),
    )
    op.create_index('ix_download_requests_user_status', 'download_requests', ['user_id', 'status'])
    
    # Create download_jobs table
    op.create_table(
        'download_jobs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('request_id', UUID(as_uuid=True), sa.ForeignKey('download_requests.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('source', job_source, nullable=False),
        sa.Column('url', sa.Text, nullable=False),
        sa.Column('destination_path', sa.Text, nullable=False),
        sa.Column('staging_path', sa.Text, nullable=False),
        sa.Column('progress', sa.Integer, nullable=False, default=0),
        sa.Column('status', job_status, nullable=False, default='QUEUED', index=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('bytes_downloaded', sa.Integer, nullable=False, default=0),
        sa.Column('total_bytes', sa.Integer, nullable=False, default=0),
        sa.Column('expected_hashes', JSONB, nullable=False, default=dict),
        sa.Column('actual_hashes', JSONB, nullable=True),
        sa.Column('hash_verified', sa.Boolean, nullable=False, default=False),
        sa.Column('error_message', sa.Text, nullable=True),
    )
    op.create_index('ix_download_jobs_request_status', 'download_jobs', ['request_id', 'status'])
    
    # Create romm_sync_log table
    op.create_table(
        'romm_sync_log',
        sa.Column('id', sa.Integer, primary_key=True, autoincrement=True),
        sa.Column('sync_type', sync_type, nullable=False),
        sa.Column('status', sync_status, nullable=False),
        sa.Column('games_added', sa.Integer, nullable=False, default=0),
        sa.Column('games_updated', sa.Integer, nullable=False, default=0),
        sa.Column('games_removed', sa.Integer, nullable=False, default=0),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_romm_sync_log_started', 'romm_sync_log', ['started_at'])
    
    # Create search_cache table
    op.create_table(
        'search_cache',
        sa.Column('key', sa.String(255), primary_key=True),
        sa.Column('source', search_source, nullable=False),
        sa.Column('query', sa.Text, nullable=False),
        sa.Column('results', JSONB, nullable=False, default=list),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_search_cache_source_expires', 'search_cache', ['source', 'expires_at'])
    
    # Create notification_log table
    op.create_table(
        'notification_log',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('event_type', notification_event, nullable=False, index=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('body', sa.Text, nullable=False),
        sa.Column('notify_type', notify_type, nullable=False, default='info'),
        sa.Column('apprise_urls', JSONB, nullable=False, default=list),
        sa.Column('status', notification_status, nullable=False, default='pending'),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_notification_log_event_created', 'notification_log', ['event_type', 'created_at'])
    op.create_index('ix_notification_log_user_status', 'notification_log', ['user_id', 'status'])


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('notification_log')
    op.drop_table('search_cache')
    op.drop_table('romm_sync_log')
    op.drop_table('download_jobs')
    op.drop_table('download_requests')
    op.drop_table('download_sources')
    op.drop_table('romm_games')
    op.drop_table('sessions')
    op.drop_table('users')
    
    # Drop enum types
    for enum_name in [
        'notification_status', 'notify_type', 'notification_event',
        'search_source', 'sync_status', 'sync_type', 'source_health',
        'source_type', 'job_source', 'job_status', 'request_status',
        'session_role', 'user_role',
    ]:
        enum_type = sa.Enum(name=enum_name)
        enum_type.drop(op.get_bind(), checkfirst=True)