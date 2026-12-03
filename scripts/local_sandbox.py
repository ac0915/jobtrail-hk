"""Create and drop only a newly generated loopback sandbox database."""
from contextlib import contextmanager
from pathlib import Path
import secrets

from psycopg import connect, sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
DETAIL_COLUMNS = 'ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS description TEXT, ADD COLUMN IF NOT EXISTS cover_letter TEXT'
URL_SCOPE_MIGRATION = ROOT / 'db/migrations/002_user_url_scope.sql'
JT_JOBS_MIGRATION = ROOT / 'db/migrations/006_jt_jobs.sql'
OWNER_EMAIL = 'antonychanop@gmail.com'
PLACEHOLDER_HASH = 'scrypt$' + '0' * 32 + '$' + '0' * 64


def apply_jt_jobs(conn):
    """Create jt_jobs with the real 006 migration; it requires the owner account to exist."""
    conn.execute(DETAIL_COLUMNS)
    conn.execute(
        'INSERT INTO public.jt_users (email, password_hash) VALUES (%s, %s) ON CONFLICT (email) DO NOTHING',
        (OWNER_EMAIL, PLACEHOLDER_HASH),
    )
    conn.commit()
    conn.execute(JT_JOBS_MIGRATION.read_text(encoding='utf-8'))
    conn.commit()


@contextmanager
def sandbox(password):
    params = dict(host='127.0.0.1', hostaddr='127.0.0.1', port=5432, dbname='postgres', user='postgres', password=password, sslmode='disable', connect_timeout=5)
    name = 'jobtrail_browser_' + secrets.token_hex(12)
    with connect(**params, autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    try:
        connection = make_conninfo(**{**params, 'dbname': name})
        with connect(connection, autocommit=True) as conn:
            conn.execute((ROOT / 'db/schema.sql').read_text(encoding='utf-8'))
            conn.execute(DETAIL_COLUMNS)
            conn.execute((ROOT / 'db/migrations/001_multi_user_expand.sql').read_text(encoding='utf-8'))
            conn.execute(URL_SCOPE_MIGRATION.read_text(encoding='utf-8'))
            apply_jt_jobs(conn)
        yield connection
    finally:
        with connect(**params, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
