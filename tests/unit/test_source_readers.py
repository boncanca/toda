import httpx
import pytest

from apps.sources.readers import MAX_BYTES, preview
from apps.sources.registry import Source


def stub(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: client(**kwargs, transport=httpx.MockTransport(handler))
    )


def test_kalshi_only_reads_public_markets(monkeypatch):
    def handler(request):
        assert request.method == "GET"
        assert request.url.host == "external-api.kalshi.com"
        assert request.url.path == "/trade-api/v2/markets"
        assert request.url.params["limit"] == "2"
        assert "Authorization" not in request.headers
        return httpx.Response(
            200,
            json={"markets": [{"ticker": "TEST-A"}, {"ticker": "TEST-B"}, {"ticker": "TEST-C"}]},
        )

    stub(monkeypatch, handler)
    assert preview(Source(name="kalshi", kind="kalshi"), 2) == [
        {"ticker": "TEST-A"},
        {"ticker": "TEST-B"},
    ]


def test_github_env_token_not_stored(monkeypatch):
    monkeypatch.setenv("TODA_TEST_TOKEN", "example-secret")

    def handler(request):
        assert request.url.host == "api.github.com"
        assert request.headers["Authorization"] == "Bearer example-secret"
        return httpx.Response(200, json=[{"number": 1}])

    stub(monkeypatch, handler)
    source = Source(
        name="github",
        kind="github",
        location="boncanca/toda",
        token_env="TODA_TEST_TOKEN",  # noqa: S106 - variable name only
    )
    assert "example-secret" not in source.model_dump_json()
    assert preview(source) == [{"number": 1}]


def test_rss_preview(monkeypatch):
    xml = b"<rss version='2.0'><channel><title>Test</title><item><title>Sample</title><link>https://example.com/a</link></item></channel></rss>"
    stub(monkeypatch, lambda _: httpx.Response(200, content=xml))
    assert preview(Source(name="news", kind="rss", location="https://example.com/feed")) == [
        {"title": "Sample", "url": "https://example.com/a"}
    ]


@pytest.mark.parametrize("kind", ["http", "procurement"])
def test_json_preview_bounded(monkeypatch, kind):
    stub(monkeypatch, lambda _: httpx.Response(200, json={"data": [1, 2, 3]}))
    assert preview(Source(name="test", kind=kind, location="https://example.com/api"), 2) == {
        "data": [1, 2]
    }


@pytest.mark.parametrize(
    "response, message",
    [
        (httpx.Response(302, headers={"location": "https://example.com/other"}), "HTTP 302"),
        (httpx.Response(200, content=b"x" * (MAX_BYTES + 1)), "size limit"),
        (httpx.Response(200, content=b"not json"), "valid JSON"),
    ],
)
def test_failed_source(monkeypatch, response, message):
    stub(monkeypatch, lambda _: response)
    with pytest.raises(ValueError, match=message):
        preview(Source(name="test", kind="http", location="https://example.com/api"))
