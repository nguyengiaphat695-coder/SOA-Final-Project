"""auth_db is owned by Alembic (services/auth-service/migrations), not by SQLAlchemy create_all.

The service talks to the tables with explicit SQL (app/repo.py) so that row locks (SELECT … FOR UPDATE, always
users first, then account_tokens / refresh_sessions — BR-AUTH-14) and conditional updates are visible and reviewable.
"""
