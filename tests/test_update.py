import io
import json
import urllib.error

import pytest

from agent import update


@pytest.fixture
def github(monkeypatch):
    """Answer the next check with these bytes, or raise this error."""
    def answer(reply, current="1.9.0"):
        def urlopen(url, timeout):
            assert url == update.LATEST and timeout == update.LIMIT_S
            if isinstance(reply, Exception):
                raise reply
            return io.BytesIO(reply)
        monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(update, "__version__", current)
        return update.newer_version()
    return answer


@pytest.mark.parametrize("tag, current, newer", [
    ("v1.10.0", "1.9.0", "1.10.0"), ("v1.10", "1.9.0", "1.10.0"), ("2.0.0", "1.99.99", "2.0.0"),
    ("v1.9.0", "1.9.0", None), ("v1.9", "1.9.0", None), ("v1.9.0", "1.10.0", None)])
def test_versions_are_compared_as_numbers(github, tag, current, newer):
    assert github(json.dumps({"tag_name": tag}).encode(), current) == newer


@pytest.mark.parametrize("reply", [
    urllib.error.URLError("offline"), TimeoutError(),
    urllib.error.HTTPError(update.LATEST, 403, "rate limit exceeded", {}, None),
    b"", b"<html>", b"\xff\xfe\xfa", b"[]", b"null", b"{}", b'{"tag_name": null}', b'{"tag_name": 9}',
    b'{"tag_name": "v9.0.0-beta"}', b'{"tag_name": "v9.0.0\\n"}', b'{"tag_name": "9"}',
    b'{"tag_name": "' + b"9" * 5000 + b'.0.0"}', b"[" * 200_000])
def test_a_bad_reply_means_no_update(github, reply):
    assert github(reply) is None


def test_this_version_can_be_compared():
    assert update.as_numbers(update.__version__)
