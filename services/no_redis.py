"""Stand-ins used when REDIS_URL is not set (e.g. on Vercel, which has no Redis).

PostgresStore keeps OTPs and refresh tokens in the app's own database, and
InlineQueue runs background jobs during the request instead of in a worker.
"""
import importlib
import logging
import uuid
from datetime import timedelta

import db

logger = logging.getLogger(__name__)


class PostgresStore:
    def _execute(self, sql, params=()):
        with db._conn() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS kv_store "
                "(key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at TIMESTAMPTZ NOT NULL)"
            )
            cursor = conn.execute(sql, params)
            return cursor.fetchone() if cursor.description else None

    def setex(self, key, ttl, value):
        if not isinstance(ttl, timedelta):
            ttl = timedelta(seconds=ttl)
        self._execute(
            "INSERT INTO kv_store (key, value, expires_at) VALUES (%s, %s, now() + %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at",
            (key, str(value), ttl),
        )

    def get(self, key):
        row = self._execute("SELECT value FROM kv_store WHERE key = %s AND expires_at > now()", (key,))
        # bytes, like redis-py
        return row["value"].encode() if row else None

    def delete(self, key):
        self._execute("DELETE FROM kv_store WHERE key = %s", (key,))


class InlineJob:
    def __init__(self):
        self.id = str(uuid.uuid4())


class InlineQueue:
    def enqueue(self, func, *args, **kwargs):
        kwargs.pop("retry", None)
        try:
            if isinstance(func, str):
                module, name = func.rsplit(".", 1)
                func = getattr(importlib.import_module(module), name)
            func(*args, **kwargs)
        except Exception:
            logger.exception("Background job failed")
        return InlineJob()
