"""Lightweight niquests mock adapter and response builders for unit tests."""

import io
import json
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

import niquests
from niquests.adapters import BaseAdapter
from urllib3.response import HTTPResponse


def mock_response(
    status_code: int,
    *,
    json_body: Any = None,
    content: bytes | None = None,
    text: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> niquests.Response:
    """Build a niquests.Response suitable for both buffered and streamed reads."""
    hdrs = dict(headers or {})
    if json_body is not None:
        raw = json.dumps(json_body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    elif text is not None:
        raw = text.encode("utf-8")
        hdrs.setdefault("Content-Type", "text/plain; charset=utf-8")
    elif content is not None:
        raw = content
    else:
        raw = b""

    response = niquests.Response()
    response.status_code = status_code
    response.headers.update(hdrs)
    response.raw = HTTPResponse(
        body=io.BytesIO(raw),
        headers=hdrs,
        status=status_code,
        preload_content=False,
    )
    response.encoding = "utf-8"
    return response


def request_path(request: niquests.PreparedRequest) -> str:
    return urlsplit(request.url or "").path


def request_json(request: niquests.PreparedRequest) -> Any:
    body = request.body
    if isinstance(body, bytes):
        return json.loads(body.decode("utf-8"))
    if isinstance(body, str):
        return json.loads(body)
    raise AssertionError(f"Expected JSON request body, got {type(body).__name__}")


class MockAdapter(BaseAdapter):
    """Mountable niquests adapter that routes requests to a handler function."""

    def __init__(
        self,
        handler: Callable[[niquests.PreparedRequest], niquests.Response],
    ) -> None:
        super().__init__()
        self._handler = handler

    def send(
        self,
        request: niquests.PreparedRequest,
        **kwargs: Any,
    ) -> niquests.Response:
        response = self._handler(request)
        response.request = request
        response.url = request.url
        return response

    def close(self) -> None:
        pass


def mount_mock(
    session: niquests.Session,
    handler: Callable[[niquests.PreparedRequest], niquests.Response],
) -> niquests.Session:
    adapter = MockAdapter(handler)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session
