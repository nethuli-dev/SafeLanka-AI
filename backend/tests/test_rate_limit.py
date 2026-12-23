"""Unit tests for app.core.rate_limit: the limiter, client identification and settings.

A fake clock makes every timing exact; nothing sleeps.
"""

import pytest

from app.core import rate_limit
from app.core.rate_limit import SlidingWindowRateLimiter, client_address, load_rate_limit_settings


class FakeClock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


# --- Sliding window ------------------------------------------------------------

def test_allows_up_to_the_limit_then_refuses_with_the_wait(clock):
    limiter = SlidingWindowRateLimiter(60, clock=clock)

    assert [limiter.hit("a", 3) for _ in range(3)] == [None, None, None]
    assert limiter.hit("a", 3) == pytest.approx(60.0)
    clock.now += 15
    assert limiter.hit("a", 3) == pytest.approx(45.0)


def test_window_slides_one_hit_at_a_time(clock):
    limiter = SlidingWindowRateLimiter(60, clock=clock)
    for offset in (0, 10, 20):
        clock.now = 1000 + offset
        assert limiter.hit("a", 3) is None

    clock.now = 1059.9
    assert limiter.hit("a", 3) == pytest.approx(0.1)
    clock.now = 1060.0          # the first hit is now exactly one window old
    assert limiter.hit("a", 3) is None
    assert limiter.hit("a", 3) == pytest.approx(10.0)  # the next to expire is the hit at 1010


def test_refused_hits_are_not_recorded(clock):
    limiter = SlidingWindowRateLimiter(60, clock=clock)
    limiter.hit("a", 1)
    for _ in range(50):
        limiter.hit("a", 1)
    clock.now += 60
    assert limiter.hit("a", 1) is None  # retrying while refused does not extend the wait


def test_keys_are_independent(clock):
    limiter = SlidingWindowRateLimiter(60, clock=clock)
    assert limiter.hit("a", 1) is None
    assert limiter.hit("a", 1) is not None
    assert limiter.hit("b", 1) is None
    assert limiter.hit(("/api/ask", "a"), 1) is None


def test_memory_is_bounded_by_dropping_the_least_recently_seen_key(clock):
    limiter = SlidingWindowRateLimiter(60, max_keys=2, clock=clock)
    limiter.hit("a", 1)
    limiter.hit("b", 1)
    limiter.hit("a", 1)  # refused, but "a" is now the most recently seen
    limiter.hit("c", 1)  # drops "b"
    assert len(limiter) == 2
    assert limiter.hit("a", 1) is not None  # still limited: kept
    assert limiter.hit("b", 1) is None      # forgotten: allowed again


@pytest.mark.parametrize("window, max_keys, limit", [(0, 10, 1), (-1, 10, 1), (60, 0, 1), (60, 10, 0)])
def test_invalid_limiter_arguments_are_refused(window, max_keys, limit):
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(window, max_keys=max_keys).hit("a", limit)


# --- Client identification -------------------------------------------------------

def scope(peer="203.0.113.7", forwarded=()):
    return {
        "client": (peer, 50000) if peer is not None else None,
        "headers": [(b"x-forwarded-for", value.encode("latin-1")) for value in forwarded],
    }


def test_without_trusted_proxies_the_connection_address_is_used_and_headers_are_ignored():
    assert client_address(scope(forwarded=["198.51.100.1"]), 0) == "203.0.113.7"


def test_one_trusted_proxy_uses_the_address_it_appended():
    # The client forged "1.2.3.4"; the proxy appended the real address on the right.
    assert client_address(scope(peer="10.0.0.5", forwarded=["1.2.3.4, 198.51.100.1"]), 1) == "198.51.100.1"


def test_two_trusted_proxies_skip_the_nearer_proxy():
    header = ["1.2.3.4, 198.51.100.1, 10.0.0.9"]
    assert client_address(scope(peer="10.0.0.5", forwarded=header), 2) == "198.51.100.1"


def test_repeated_forwarded_headers_are_combined_in_order():
    headers = ["1.2.3.4", "198.51.100.1"]
    assert client_address(scope(peer="10.0.0.5", forwarded=headers), 1) == "198.51.100.1"


@pytest.mark.parametrize("forwarded", [[], ["not-an-ip"], ["198.51.100.1, 2001:db8::zz"]])
def test_missing_short_or_malformed_forwarded_header_falls_back_to_the_connection(forwarded):
    assert client_address(scope(peer="10.0.0.5", forwarded=forwarded), 1) == "10.0.0.5"


def test_too_few_entries_for_the_configured_proxies_falls_back_to_the_connection():
    assert client_address(scope(peer="10.0.0.5", forwarded=["198.51.100.1"]), 2) == "10.0.0.5"


def test_ipv6_clients_are_grouped_by_64_network():
    first = client_address(scope(peer="2001:db8:1:2::1"), 0)
    second = client_address(scope(peer="2001:db8:1:2:ffff::9"), 0)
    other = client_address(scope(peer="2001:db8:1:3::1"), 0)
    assert first == second == "2001:db8:1:2::/64"
    assert other != first


def test_ipv4_mapped_ipv6_is_the_ipv4_client():
    assert client_address(scope(peer="::ffff:203.0.113.7"), 0) == "203.0.113.7"


@pytest.mark.parametrize("peer", [None, "testclient", ""])
def test_unknown_connection_address_shares_one_key(peer):
    assert client_address(scope(peer=peer), 0) == rate_limit.UNKNOWN_CLIENT


# --- Settings ---------------------------------------------------------------------

RATE_LIMIT_VARIABLES = (
    "RATE_LIMIT_ENABLED", "RATE_LIMIT_WINDOW_SECONDS", "RATE_LIMIT_ASK_REQUESTS",
    "RATE_LIMIT_SEARCH_REQUESTS", "TRUSTED_PROXY_HOPS",
)


@pytest.fixture
def clean_settings(monkeypatch):
    for name in RATE_LIMIT_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_defaults_follow_public_deployment(clean_settings):
    local = load_rate_limit_settings(public_deployment=False)
    public = load_rate_limit_settings(public_deployment=True)

    assert local.enabled is False and public.enabled is True
    assert public.window_seconds == 60
    assert dict(public.limits) == {"/api/ask": 10, "/api/search": 30}
    assert public.trusted_proxy_hops == 0


def test_settings_are_configurable(clean_settings):
    clean_settings.setenv("RATE_LIMIT_ENABLED", "true")
    clean_settings.setenv("RATE_LIMIT_WINDOW_SECONDS", "120")
    clean_settings.setenv("RATE_LIMIT_ASK_REQUESTS", "5")
    clean_settings.setenv("RATE_LIMIT_SEARCH_REQUESTS", "50")
    clean_settings.setenv("TRUSTED_PROXY_HOPS", "1")

    settings = load_rate_limit_settings(public_deployment=False)

    assert settings.enabled is True and settings.window_seconds == 120
    assert dict(settings.limits) == {"/api/ask": 5, "/api/search": 50}
    assert settings.trusted_proxy_hops == 1


def test_rate_limiting_cannot_be_disabled_on_a_public_deployment(clean_settings):
    clean_settings.setenv("RATE_LIMIT_ENABLED", "false")

    with pytest.raises(ValueError, match="cannot be false when PUBLIC_DEPLOYMENT is true"):
        load_rate_limit_settings(public_deployment=True)
    assert load_rate_limit_settings(public_deployment=False).enabled is False


@pytest.mark.parametrize("name, value", [
    ("RATE_LIMIT_ENABLED", "maybe"),
    ("RATE_LIMIT_WINDOW_SECONDS", "0"),
    ("RATE_LIMIT_WINDOW_SECONDS", "1.5"),
    ("RATE_LIMIT_ASK_REQUESTS", "-1"),
    ("RATE_LIMIT_ASK_REQUESTS", "ten"),
    ("RATE_LIMIT_SEARCH_REQUESTS", "100000"),
    ("TRUSTED_PROXY_HOPS", "6"),
    ("TRUSTED_PROXY_HOPS", "-1"),
])
def test_invalid_settings_are_refused_by_name_without_echoing_the_value(clean_settings, name, value):
    clean_settings.setenv(name, value)

    with pytest.raises(ValueError, match=name) as caught:
        load_rate_limit_settings(public_deployment=True)
    assert repr(value) not in str(caught.value) and f"got {value}" not in str(caught.value)
