from openops.api.ratelimit import LoginRateLimiter


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_blocks_after_five_failures_within_window() -> None:
    clock = Clock()
    limiter = LoginRateLimiter(max_failures=5, window_s=300, clock=clock)
    for _ in range(5):
        assert not limiter.blocked("1.2.3.4")
        limiter.record_failure("1.2.3.4")
    assert limiter.blocked("1.2.3.4")
    assert not limiter.blocked("5.6.7.8")


def test_window_expires() -> None:
    clock = Clock()
    limiter = LoginRateLimiter(max_failures=5, window_s=300, clock=clock)
    for _ in range(5):
        limiter.record_failure("1.2.3.4")
    clock.now = 301
    assert not limiter.blocked("1.2.3.4")


def test_success_resets() -> None:
    limiter = LoginRateLimiter(max_failures=2, window_s=300, clock=Clock())
    limiter.record_failure("1.2.3.4")
    limiter.reset("1.2.3.4")
    limiter.record_failure("1.2.3.4")
    assert not limiter.blocked("1.2.3.4")


def test_request_limiter_admits_up_to_the_limit_per_window() -> None:
    from openops.api.ratelimit import RequestRateLimiter

    clock = Clock()
    limiter = RequestRateLimiter(max_requests=3, window_s=60, clock=clock)
    assert [limiter.admit("a") for _ in range(3)] == [None, None, None]
    clock.now = 10
    assert limiter.admit("a") == 50  # seconds until the oldest request leaves the window
    assert limiter.admit("b") is None  # each key has its own budget
    clock.now = 60.5
    assert limiter.admit("a") is None


def test_rejected_requests_do_not_use_the_budget() -> None:
    from openops.api.ratelimit import RequestRateLimiter

    clock = Clock()
    limiter = RequestRateLimiter(max_requests=1, window_s=60, clock=clock)
    assert limiter.admit("a") is None
    for _ in range(10):
        assert limiter.admit("a") is not None
    clock.now = 60.1
    assert limiter.admit("a") is None


def test_retry_after_is_at_least_one_second() -> None:
    from openops.api.ratelimit import RequestRateLimiter

    clock = Clock()
    limiter = RequestRateLimiter(max_requests=1, window_s=60, clock=clock)
    limiter.admit("a")
    clock.now = 59.9
    assert limiter.admit("a") == 1
