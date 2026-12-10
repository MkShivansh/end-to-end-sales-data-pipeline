"""MySQL connection management and schema initialization utilities.

Reads database credentials from environment variables / local .env file
so passwords are never hardcoded in source files.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import mysql.connector
from mysql.connector.abstracts import MySQLConnectionAbstract

from src.config import PROJECT_ROOT, load_env_file, setup_logging

SCHEMA_FILE_PATH: Path = PROJECT_ROOT / "sql" / "schema.sql"

_PLACEHOLDER_VALUES = {
    "",
    "your_mysql_username",
    "your_mysql_password",
}


@dataclass(frozen=True)
class MySQLConfig:
    """Validated MySQL connection settings loaded from environment variables."""

    host: str
    port: int
    database: str
    user: str
    password: str

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "MySQLConfig":
        """Build MySQLConfig from environment variables (loading .env if present)."""
        load_env_file(env_path)

        host = os.getenv("MYSQL_HOST", "localhost").strip()
        port_raw = os.getenv("MYSQL_PORT", "3306").strip()
        database = os.getenv("MYSQL_DATABASE", "sales_dw").strip()
        user = os.getenv("MYSQL_USER", "").strip()
        password = os.getenv("MYSQL_PASSWORD", "")

        missing: list[str] = []
        if not host:
            missing.append("MYSQL_HOST")
        if not database:
            missing.append("MYSQL_DATABASE")
        if user in _PLACEHOLDER_VALUES:
            missing.append("MYSQL_USER")
        if password.strip() in _PLACEHOLDER_VALUES:
            missing.append("MYSQL_PASSWORD")

        if missing:
            raise ValueError(
                "Missing or placeholder MySQL configuration for: "
                f"{', '.join(missing)}. Copy .env.example to .env and set valid credentials."
            )

        try:
            port = int(port_raw)
        except ValueError as exc:
            raise ValueError(f"MYSQL_PORT must be an integer, got '{port_raw}'.") from exc

        return cls(
            host=host,
            port=port,
            database=database,
            user=user,
            password=password,
        )


def get_connection(
    config: MySQLConfig,
    include_database: bool = True,
) -> MySQLConnectionAbstract:
    """Create a new MySQL connection with explicit transaction control."""
    kwargs: dict[str, object] = {
        "host": config.host,
        "port": config.port,
        "user": config.user,
        "password": config.password,
        "autocommit": False,
        "charset": "utf8mb4",
    }
    if include_database:
        kwargs["database"] = config.database

    return mysql.connector.connect(**kwargs)


@contextmanager
def database_session(
    config: MySQLConfig,
    include_database: bool = True,
) -> Iterator[MySQLConnectionAbstract]:
    """Context manager that commits on success, rolls back on error, and closes."""
    conn = get_connection(config, include_database=include_database)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_database_exists(config: MySQLConfig) -> None:
    """Create the target analytical database if it does not already exist."""
    logger = setup_logging()
    # Validate database identifier conservatively before interpolating into DDL.
    if not config.database.replace("_", "").isalnum():
        raise ValueError(f"Unsafe database name: '{config.database}'")

    with database_session(config, include_database=False) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{config.database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
        finally:
            cursor.close()
    logger.info("Ensured MySQL database '%s' exists", config.database)


def execute_schema_file(
    config: MySQLConfig,
    schema_path: Path | None = None,
) -> None:
    """Execute DDL statements in sql/schema.sql to create Star Schema tables."""
    logger = setup_logging()
    target_path = schema_path or SCHEMA_FILE_PATH
    if not target_path.exists():
        raise FileNotFoundError(f"Schema SQL file not found: {target_path}")

    ensure_database_exists(config)
    raw_sql = target_path.read_text(encoding="utf-8")

    # Strip full-line SQL comments before splitting statements by semicolon.
    cleaned_lines = [
        line for line in raw_sql.splitlines() if not line.strip().startswith("--")
    ]
    statements = [
        stmt.strip() for stmt in "\n".join(cleaned_lines).split(";") if stmt.strip()
    ]

    with database_session(config, include_database=True) as conn:
        cursor = conn.cursor()
        try:
            for statement in statements:
                cursor.execute(statement)
        finally:
            cursor.close()

    logger.info("Executed schema DDL from %s (%d statements)", target_path.name, len(statements))
