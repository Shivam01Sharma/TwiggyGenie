"""The weather service, with a local stand-in for Open-Meteo. No test reaches the internet."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from app.services import weather


@pytest.fixture
def provider(monkeypatch):
    """Answers with `status`, `body` and `delay`, and remembers what it was asked."""
    state = SimpleNamespace(status=200, body={}, delay=0.0, asked=[])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state.asked.append(parse_qs(urlsplit(self.path).query))
            time.sleep(state.delay)
            self.send_response(state.status)
            self.end_headers()
            try:
                self.wfile.write(state.body if isinstance(state.body, bytes) else reply(state.body))
            except OSError:
                pass  # the service has hung up, as it should

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(weather, "URL", f"http://127.0.0.1:{server.server_port}/v1/forecast")
    weather.forget()
    yield state
    server.shutdown()
    server.server_close()
    weather.forget()


def reply(current):
    return json.dumps({"current": current}).encode()


def now(feels=25.0, code=0, temperature=24.6):
    return {"temperature_2m": temperature, "apparent_temperature": feels, "weather_code": code}


@pytest.mark.parametrize(
    ("feels", "code", "kind"),
    [(25, 0, "mild"), (33, 1, "hot"), (17, 3, "cold"), (25, 61, "rain"), (38, 95, "rain"),
     (25, 81, "rain"), (25, 45, "mild"), (10, 71, "cold")],
)  # fmt: skip
def test_kinds_of_weather(provider, feels, code, kind):
    provider.body = now(feels, code)
    assert weather.weather_in("Pune") == weather.Weather(25, kind)


def test_the_answer_is_kept_per_city(provider):
    provider.body = now()
    for city in ("Pune", "Pune", "Delhi", "Pune"):
        weather.weather_in(city)
    assert len(provider.asked) == 2


def test_it_is_asked_again_when_it_is_old(provider, monkeypatch):
    provider.body = now()
    monkeypatch.setattr(weather, "KEEP_SECONDS", 0)
    weather.weather_in("Pune")
    weather.weather_in("Pune")
    assert len(provider.asked) == 2


def test_only_the_city_centre_is_sent(provider):
    provider.body = now()
    weather.weather_in("Mumbai")
    asked = provider.asked[0]
    assert set(asked) == {"latitude", "longitude", "current"}
    assert (asked["latitude"], asked["longitude"]) == (["19.076"], ["72.8777"])


@pytest.mark.parametrize(
    ("status", "body"),
    [(500, {}), (429, {}), (200, b"<html>"), (200, {}), (200, now(feels=None)), (200, b"[]")],
)
def test_a_bad_answer_means_no_weather_and_is_not_repeated(provider, status, body):
    provider.status, provider.body = status, body
    assert weather.weather_in("Pune") is None
    assert weather.weather_in("Pune") is None
    assert len(provider.asked) == 1


def test_a_slow_provider_is_given_up(provider, monkeypatch):
    monkeypatch.setattr(weather, "TIMEOUT_SECONDS", 0.2)
    provider.body, provider.delay = now(), 1.0
    began = time.monotonic()
    assert weather.weather_in("Pune") is None
    assert time.monotonic() - began < 0.9


def test_an_unknown_city_is_not_asked_about(provider):
    assert weather.weather_in(None) is None
    assert weather.weather_in("Atlantis") is None
    assert provider.asked == []
