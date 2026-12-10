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
