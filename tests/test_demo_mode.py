from __future__ import annotations

from src.ai.retail_analyst_agent import answer_business_question
from src.utils.config import AppConfig, get_config
from src.utils.demo_data import load_demo_data
from src.utils.snowflake_connection import test_snowflake_connection as check_snowflake_connection


def make_demo_config() -> AppConfig:
    return AppConfig(
        snowflake_account=None,
        snowflake_user=None,
        snowflake_password=None,
        snowflake_authenticator=None,
        snowflake_private_key_file=None,
        snowflake_private_key_file_pwd=None,
        snowflake_passcode=None,
        snowflake_passcode_in_password=False,
        snowflake_role=None,
        snowflake_warehouse=None,
        snowflake_database="RETAILIQ_DB",
        snowflake_schema="MARTS",
        gcp_project_id=None,
        gcp_bucket_name=None,
        google_application_credentials=None,
        openai_api_key=None,
        demo_mode=True,
    )


def test_demo_mode_env_flag(monkeypatch) -> None:
    monkeypatch.setenv("RETAILIQ_DEMO_MODE", "true")

    assert get_config().demo_mode is True


def test_demo_data_matches_expected_loader_shape() -> None:
    metrics = load_demo_data("fetch_executive_metrics")
    stream = load_demo_data("fetch_streaming_sales_metrics")

    assert metrics.iloc[0]["total_sales"] > 0
    assert stream.iloc[0]["event_count"] > 0


def test_demo_mode_connection_check_does_not_require_snowflake() -> None:
    ok, message = check_snowflake_connection(make_demo_config())

    assert ok is True
    assert "Demo mode active" in message


def test_demo_mode_ai_analyst_uses_sample_data() -> None:
    response = answer_business_question("What are total sales and how many stores are represented?", config=make_demo_config())

    assert response.used_openai is False
    assert response.row_count == 1
    assert response.warning is not None
    assert "Demo mode" in response.warning
