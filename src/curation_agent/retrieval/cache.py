import asyncio
import hashlib
import json
import os
import sqlite3
import time

from contextlib import closing
from pathlib import Path
from typing import Awaitable, Callable, TypeVar

from dotenv import load_dotenv
from opentelemetry import trace
from pydantic import BaseModel

load_dotenv()


T = TypeVar("T", bound=BaseModel)

tracer = trace.get_tracer(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class CacheMissError(Exception):
    """Requested evidence is unavailable in replay mode."""


class RetrievalCache:

    def __init__(self):

        self.mode = os.getenv(
            "CACHE_MODE", "cached"
        ).lower()

        if self.mode not in {
            "cached", "live", "replay"
        }:
            raise ValueError(
                f"Invalid cache mode: {self.mode}"
            )

        self.path = Path(
            os.getenv(
                "CACHE_DB_PATH",
                "cache/retrieval.sqlite",
            )
        )

        if not self.path.is_absolute():
            self.path = PROJECT_ROOT / self.path

        self.ttl = int(
            os.getenv("CACHE_TTL_SECONDS", "604800")
        )

        self.failure_ttl = int(
            os.getenv("CACHE_FAILURE_TTL_SECONDS", "600")
        )

        self.version = os.getenv("CACHE_VERSION", "1")

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._initialise()

    def _connect(self):

        connection = sqlite3.connect(
            self.path,
            timeout=30,
        )

        connection.row_factory = sqlite3.Row

        return connection

    def _initialise(self):

        with closing(self._connect()) as conn:

            conn.execute("PRAGMA journal_mode=WAL")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS retrieval_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cache_key TEXT NOT NULL,
                    namespace TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    retrieved_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    cache_version TEXT NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_cache_key
                ON retrieval_cache (
                    cache_key,
                    retrieved_at DESC
                )
            """)

            conn.commit()

    def make_key(
        self,
        namespace: str,
        request: dict,
    ) -> str:

        payload = json.dumps(
            {
                "namespace": namespace,
                "request": request,
                "version": self.version,
            },
            sort_keys=True,
            ensure_ascii=False,
        )

        return hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest()

    def get(
        self,
        cache_key: str,
        model: type[T],
        ignore_expiration: bool = False,
    ) -> T | None:

        with closing(self._connect()) as conn:

            row = conn.execute(
                """
                SELECT result_json, expires_at
                FROM retrieval_cache
                WHERE cache_key = ?
                ORDER BY retrieved_at DESC, id DESC
                LIMIT 1
                """,
                (cache_key,),
            ).fetchone()

        if row is None:
            return None

        if (
            not ignore_expiration
            and row["expires_at"] <= time.time()
        ):
            return None

        return model.model_validate_json(
            row["result_json"]
        )

    def put(
        self,
        cache_key: str,
        namespace: str,
        request: dict,
        result: BaseModel,
    ) -> None:

        success = bool(
            getattr(result, "success", True)
        )

        now = time.time()

        ttl = (
            self.ttl
            if success
            else self.failure_ttl
        )

        with closing(self._connect()) as conn:

            conn.execute(
                """
                INSERT INTO retrieval_cache (
                    cache_key,
                    namespace,
                    request_json,
                    result_json,
                    success,
                    retrieved_at,
                    expires_at,
                    cache_version
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    namespace,
                    json.dumps(
                        request,
                        ensure_ascii=False,
                    ),
                    result.model_dump_json(),
                    int(success),
                    now,
                    now + ttl,
                    self.version,
                ),
            )

            conn.commit()

    async def get_or_fetch(
            self,
            namespace: str,
            request: dict,
            model: type[T],
            fetcher: Callable[[], Awaitable[T]],
        ) -> T:

            key = self.make_key(namespace, request)

            print(f"[CACHE] Mode: {self.mode}")
            print(f"[CACHE] Database: {self.path}")
            print(f"[CACHE] Request: {request}")
            print(f"[CACHE] Key: {key[:16]}")

            with tracer.start_as_current_span(
                "retrieval.cache"
            ) as span:

                span.set_attribute("cache.namespace", namespace)
                span.set_attribute("cache.mode", self.mode)
                span.set_attribute("cache.key", key)

                if self.mode != "live":

                    cached = await asyncio.to_thread(
                        self.get,
                        key,
                        model,
                        self.mode == "replay",
                    )

                    if cached is not None:

                        print("[CACHE] HIT")

                        span.set_attribute("cache.hit", True)

                        return cached

                print("[CACHE] MISS")

                span.set_attribute("cache.hit", False)

                if self.mode == "replay":
                    raise CacheMissError(
                        "Resource unavailable in replay cache"
                    )

                print("[CACHE] Fetching from internet")

                result = await fetcher()

            await asyncio.to_thread(
                self.put,
                key,
                namespace,
                request,
                result,
            )

            print("[CACHE] Result stored")

            span.set_attribute("cache.stored", True)

            return result


cache = RetrievalCache()