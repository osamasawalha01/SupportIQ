from unittest.mock import Mock

import pytest

from supportiq import dashboard_client as client

TOKEN = "siq-dashboard." + "x" * 43


@pytest.fixture
def local_http(monkeypatch):
    connection = Mock()
    response = Mock()
    response.status = 200
    response.headers.get_content_type.return_value = "application/json"
    connection.getresponse.return_value.__enter__ = Mock(return_value=response)
    connection.getresponse.return_value.__exit__ = Mock(return_value=False)
    request = Mock(return_value=connection)
    monkeypatch.setattr(client, "HTTPConnection", request)
    yield connection, response
    if connection.request.called:
        body = connection.request.call_args.kwargs.get("body")
        named = body and b'"username"' in body
        request.assert_called_with("127.0.0.1", 8766, timeout=12 if named else 3.5)
        connection.close.assert_called()


def test_login_and_logout_use_bounded_loopback_transport(local_http):
    connection, response = local_http
    response.read.return_value = (
        f'{{"schema_version":1,"token":"{TOKEN}","expires_in_seconds":900}}'.encode()
    )
    assert client.sign_in("synthetic-secret").token == TOKEN
    assert connection.request.call_args.args == ("POST", "/v1/dashboard/session")
    assert "Authorization" not in connection.request.call_args.kwargs["headers"]
    assert (
        connection.request.call_args.kwargs["body"] == b'{"secret":"synthetic-secret"}'
    )
    response.status = 204
    client.sign_out(TOKEN)
    assert connection.request.call_args.args == ("DELETE", "/v1/dashboard/session")
    assert (
        connection.request.call_args.kwargs["headers"]["Authorization"]
        == f"Bearer {TOKEN}"
    )


def test_rejects_cross_purpose_grant_and_oversized_login_before_sending(local_http):
    connection, response = local_http
    with pytest.raises(client.DashboardRejected) as invalid:
        client.sign_in("a" * 65)
    assert invalid.value.status == 400
    connection.request.assert_not_called()
    response.read.return_value = b'{"schema_version":1,"token":"feedback-only-value"}'
    with pytest.raises(client.DashboardRejected) as bad_grant:
        client.sign_in("synthetic-secret")
    assert bad_grant.value.status == 503


@pytest.mark.parametrize(
    ("status", "media", "body", "expected"),
    [
        (401, "application/json", b"private error", 401),
        (302, "application/json", b"private redirect", 302),
        (200, "text/html", b"private HTML", 503),
        (200, "application/json", b" " * (64 * 1024 + 1), 503),
        (200, "application/json", b'{"schema_version":97}', 503),
    ],
)
def test_unverified_responses_do_not_propagate_body_or_redirect(
    local_http, status, media, body, expected
):
    connection, response = local_http
    response.status = status
    response.headers.get_content_type.return_value = media
    response.read.return_value = body
    with pytest.raises(client.DashboardRejected) as rejected:
        client.operations(TOKEN)
    assert rejected.value.status == expected
    assert str(rejected.value) == str(expected)
    assert connection.request.call_count == 1


def test_transport_failure_does_not_echo_exception(local_http):
    connection, _ = local_http
    connection.request.side_effect = TimeoutError("private connection details")
    with pytest.raises(client.DashboardRejected) as failure:
        client.status(TOKEN)
    assert failure.value.status == 503 and "private" not in str(failure.value)


def test_named_admin_login_has_bounded_hash_time(local_http):
    _, response = local_http
    response.read.return_value = (
        f'{{"schema_version":1,"token":"{TOKEN}","expires_in_seconds":900}}'.encode()
    )
    assert client.sign_in("synthetic example", "demo").token == TOKEN
