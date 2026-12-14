import httpx
import pytest

from focuslock_agent.api import ApiClient, ApiError, Status, Unauthorized, Unavailable
from tests.fake_backend import FakeBackend
from tests.helpers import status_json


def client(handler, token="t"):
    return ApiClient("http://backend", token, transport=httpx.MockTransport(handler))


def test_sends_bearer_token_and_parses_state():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers.get("authorization")
        seen["path"] = req.url.path
        return httpx.Response(200, json=status_json(verified=90, debt_req=60, debt_done=60))

    st = Status.parse(client(handler).state())
    assert seen == {"auth": "Bearer t", "path": "/api/v1/state"}
    assert (st.day_status, st.locked, st.verified, st.required) == ("ACTIVE", True, 90, 420)
    assert (st.debt.done, st.debt.required, st.target.done) == (60, 60, 30)


def test_401_raises_unauthorized():
    backend = FakeBackend()
    backend.fail_with = 401
    with pytest.raises(Unauthorized) as exc:
        backend.client_factory()("http://backend", "t").state()
    assert exc.value.code == "device_revoked"


def test_4xx_raises_api_error_with_code():
    api = FakeBackend().client_factory()("http://backend")
    with pytest.raises(ApiError) as exc:
        api.claim("WRONG-CODE", "Mac")
    assert (exc.value.status, exc.value.code) == (400, "invalid_pairing_code")


def test_5xx_and_network_errors_are_unavailable():
    with pytest.raises(Unavailable):
        client(lambda req: httpx.Response(503)).state()

    def boom(req):
        raise httpx.ConnectError("offline")

    with pytest.raises(Unavailable):
        client(boom).state()
