"""Snowflake connection helpers for RetailIQ."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import snowflake.connector
from snowflake.connector import SnowflakeConnection
from snowflake.connector.errors import Error as SnowflakeError

from src.utils.config import AppConfig, SNOWFLAKE_REQUIRED_CONFIG, get_config


logger = logging.getLogger(__name__)


class SnowflakeConfigurationError(RuntimeError):
    """Raised when required Snowflake settings are missing."""


def _resolve_private_key_file(private_key_file: str) -> str:
    """Resolve local and container-style Snowflake private key paths."""
    private_key_path = Path(private_key_file).expanduser()
    if private_key_path.exists():
        return str(private_key_path)

    airflow_prefix = "/opt/airflow/retailiq/"
    if private_key_file.startswith(airflow_prefix):
        project_root = Path(__file__).resolve().parents[2]
        local_path = project_root / private_key_file.removeprefix(airflow_prefix)
        if local_path.exists():
            return str(local_path)

    raise SnowflakeConfigurationError(
        "Snowflake private key file was not found. "
        f"Set SNOWFLAKE_PRIVATE_KEY_FILE to a local path, such as {Path(__file__).resolve().parents[2] / 'secrets/snowflake/retailiq_airflow_key.p8'}."
    )


def get_snowflake_connection(config: AppConfig | None = None) -> SnowflakeConnection:
    """Create a reusable Snowflake connection from environment configuration."""
    config = config or get_config()
    if config.demo_mode:
        raise SnowflakeConfigurationError("Demo mode is active. Snowflake connections are disabled.")

    missing = config.missing(SNOWFLAKE_REQUIRED_CONFIG)
    authenticator = (config.snowflake_authenticator or "snowflake").lower()
    if authenticator == "snowflake_jwt" and not config.snowflake_private_key_file:
        missing.append("snowflake_private_key_file")
    if authenticator in {"snowflake", "username_password_mfa"} and not config.snowflake_password:
        missing.append("snowflake_password")
    if missing:
        readable = ", ".join(missing)
        raise SnowflakeConfigurationError(f"Missing Snowflake configuration: {readable}")

    connection_kwargs = {
        "account": config.snowflake_account,
        "user": config.snowflake_user,
        "warehouse": config.snowflake_warehouse,
        "database": config.snowflake_database,
        "schema": config.snowflake_schema,
    }
    if config.snowflake_password and authenticator != "snowflake_jwt":
        connection_kwargs["password"] = config.snowflake_password
    if config.snowflake_authenticator:
        connection_kwargs["authenticator"] = config.snowflake_authenticator
    if authenticator == "snowflake_jwt":
        connection_kwargs["private_key_file"] = _resolve_private_key_file(config.snowflake_private_key_file)
        if config.snowflake_private_key_file_pwd:
            connection_kwargs["private_key_file_pwd"] = config.snowflake_private_key_file_pwd
    elif config.snowflake_authenticator:
        connection_kwargs["client_request_mfa_token"] = True
        connection_kwargs["client_store_temporary_credential"] = True
    if config.snowflake_passcode:
        connection_kwargs["passcode"] = config.snowflake_passcode
    if config.snowflake_passcode_in_password:
        connection_kwargs["passcode_in_password"] = True
    if config.snowflake_role:
        connection_kwargs["role"] = config.snowflake_role

    try:
        return snowflake.connector.connect(**connection_kwargs)
    except SnowflakeError as exc:
        logger.exception("Snowflake connection failed")
        raise ConnectionError(f"Unable to connect to Snowflake: {exc}") from exc


@contextmanager
def snowflake_connection(config: AppConfig | None = None) -> Iterator[SnowflakeConnection]:
    """Context manager that closes the Snowflake connection after use."""
    connection = get_snowflake_connection(config)
    try:
        yield connection
    finally:
        connection.close()


def test_snowflake_connection(config: AppConfig | None = None) -> tuple[bool, str]:
    """Return a lightweight connection status tuple for the Streamlit app."""
    config = config or get_config()
    if config.demo_mode:
        return True, "Demo mode active. Snowflake is not queried."

    try:
        with snowflake_connection(config) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_WAREHOUSE()")
                database, schema, warehouse = cursor.fetchone()
        return True, f"Connected to {database}.{schema} using warehouse {warehouse}."
    except SnowflakeConfigurationError as exc:
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001 - status checks should never crash the app
        logger.warning("Snowflake status check failed: %s", exc)
        return False, f"Snowflake connection check failed: {exc}"
