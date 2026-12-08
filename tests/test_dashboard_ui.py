from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from supportiq import dashboard_client as client
from supportiq import dashboard_ui as ui
from supportiq.data.dashboard_receipts import read_dashboard_receipts
from supportiq.schemas.dashboard import (
    ArtifactUnavailable,
    DashboardStatus,
    Fraction,
    OperationalCohort,
    OperationalMeasurement,
    SessionGrant,
)

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "siq-dashboard." + "x" * 43
SECRET = "synthetic-secret"


def metric(state="visible", kind="no_eligible_evidence_rate"):
    return OperationalMeasurement(
        schema_version=1,
        cohort=OperationalCohort(schema_version=1, week_start_utc=date(2026, 11, 30)),
        metric=kind,
        state=state,
        value=Fraction(numerator=4, denominator=8) if state == "visible" else None,
    )


@pytest.fixture
def dashboard(monkeypatch):
    api = Mock()
    api.sign_in.return_value = SessionGrant(schema_version=1, token=TOKEN)
    api.status.return_value = DashboardStatus(
        schema_version=1, persistence="configured"
    )
    api.operations.return_value = metric()
    api.evaluation.return_value = read_dashboard_receipts(ROOT)
    monkeypatch.setattr(ui, "client", api)
    api.DashboardRejected = client.DashboardRejected
    clock = Mock(return_value=100)
    monkeypatch.setattr(ui, "monotonic", clock)
    return api, clock


def start(language="en", *, login=True):
    app = AppTest.from_string(
        "from supportiq.dashboard_ui import render\nrender()"
    ).run()
    app.radio[0].set_value(language).run()
    if login:
        app.text_input[0].set_value(SECRET)
        app.button[0].click().run()
    assert not app.exception
    return app


def content(app):
    return "\n".join(element.value for element in app.get("html"))


def button(app, label):
    return next(item for item in app.button if item.label == label)


@pytest.mark.parametrize(("language", "direction"), [("en", "ltr"), ("ar", "rtl")])
def test_bilingual_pages_accessible_metrics_and_isolated_identifiers(
    dashboard, language, direction
):
    api, _ = dashboard
    app = start(language)
    first = content(app)
    assert f'lang="{language}" dir="{direction}"' in first
    assert "2026-11-30 → 2026-12-07 UTC" in first
    assert "4 / 8" in first
    api.operations.assert_called_with(TOKEN)
    assert TOKEN not in first and SECRET not in first

    app.radio[1].set_value("retrieval").run()
    evaluation = content(app)
    assert "99 / 120" in evaluation and "30 / 48" in evaluation
    assert "26 / 30" in evaluation and "158.83" in evaluation
    assert (
        "<table" in evaluation
        and 'scope="row"' in evaluation
        and "<caption>" in evaluation
    )
    assert '<code dir="ltr">cloudflare-v2.0.0</code>' in evaluation
    assert (
        "تاريخًا للقياس" if language == "ar" else "no measurement timestamp"
    ) in evaluation
    assert "4 / 8" not in evaluation

    app.radio[1].set_value("knowledge").run()
    review = content(app)
    assert "48 / 104" in review
    assert (
        "رُفض الدمج الآلي" if language == "ar" else "Automated merge rejected"
    ) in review

    app.radio[1].set_value("corpus").run()
    corpus = content(app)
    assert "116 / 1,243" in corpus and "5 / 9" in corpus
    assert ("قيد الانتظار" if language == "ar" else "Pending") in corpus
    assert ("غير مكتمل" if language == "ar" else "Incomplete") in corpus
    assert app.session_state[ui._SESSION].token == TOKEN


@pytest.mark.parametrize(
    ("new_state", "label"),
    [
        ("suppressed", "Suppressed"),
        ("unavailable", "Unavailable"),
        ("disabled", "Disabled"),
    ],
)
def test_refresh_evicts_previously_rendered_counts_and_keeps_token(
    dashboard, new_state, label
):
    api, _ = dashboard
    app = start()
    assert "4 / 8" in content(app)
    api.operations.return_value = metric(new_state)
    button(app, "Refresh").click().run()
    assert label in content(app)
    assert "4 / 8" not in content(app) and "50.0%" not in content(app)
    assert app.session_state[ui._SESSION].token == TOKEN


@pytest.mark.parametrize(
    "event",
    [
        "logout",
        "expired",
        "idle",
        "status_denied",
        "failed_refresh",
        "unexpected_metric",
    ],
)
def test_session_loss_clears_protected_output_even_if_revocation_fails(
    dashboard, event
):
    api, clock = dashboard
    app = start()
    assert "4 / 8" in content(app)
    api.sign_out.side_effect = client.DashboardRejected(503)
    if event == "logout":
        button(app, "Sign out").click().run()
    elif event in {"expired", "idle"}:
        clock.return_value = 1000 if event == "expired" else 400
        app.run()
    else:
        if event == "status_denied":
            api.status.side_effect = client.DashboardRejected(401)
        elif event == "failed_refresh":
            api.operations.side_effect = client.DashboardRejected(503)
        else:
            api.operations.return_value = metric(
                "unavailable", "user_reported_missing_detail"
            )
        button(app, "Refresh").click().run()
        assert "could not be verified" in app.warning[0].value
    assert not app.exception
    assert ui._SESSION not in app.session_state
    assert "4 / 8" not in content(app) and TOKEN not in content(app)
    assert app.text_input[0].label == "Owner secret"
    api.sign_out.assert_called_with(TOKEN)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, "owner secret was rejected"),
        (429, "Too many attempts"),
        (503, "is unavailable"),
    ],
)
def test_login_errors_do_not_echo_secret_or_create_session(dashboard, status, error):
    api, _ = dashboard
    api.sign_in.side_effect = client.DashboardRejected(status)
    app = start()
    assert error in app.error[0].value
    assert SECRET not in app.error[0].value and ui._SESSION not in app.session_state
    api.operations.assert_not_called()


def test_missing_artifact_and_escaping_are_safe(dashboard):
    api, _ = dashboard
    views = api.evaluation.return_value
    unavailable = ArtifactUnavailable(reason="identity_mismatch")
    api.evaluation.return_value = views.model_copy(
        update={
            "retrieval": unavailable,
            "corpus": unavailable,
            "grouping": unavailable,
            "local_generation": unavailable,
            "groq_generation": views.groq_generation.model_copy(
                update={
                    "drafts": (
                        views.groq_generation.drafts[0].model_copy(
                            update={"model": '<img src="bad">'}
                        ),
                    )
                }
            ),
        }
    )
    app = start()
    for page in ("retrieval", "knowledge", "corpus"):
        app.radio[1].set_value(page).run()
        assert "could not be verified" in content(app)
        assert not app.exception
    assert "&lt;img src=&quot;bad&quot;&gt;" in content(app)
    assert '<img src="bad">' not in content(app)


def test_expiry_during_revalidation_prevents_rendering_the_response(dashboard):
    api, clock = dashboard
    app = start()
    assert "4 / 8" in content(app)

    def late_response(_):
        clock.return_value = 1000
        return metric()

    api.operations.side_effect = late_response
    button(app, "Refresh").click().run()
    assert not app.exception and ui._SESSION not in app.session_state
    assert "4 / 8" not in content(app)
