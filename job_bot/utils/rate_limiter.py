from __future__ import annotations

import random
import time
from dataclasses import dataclass, field


@dataclass
class RateLimiter:
    page_delay_min: float = 3.0
    page_delay_max: float = 8.0
    # Circuit breaker: disable after this many consecutive CAPTCHAs
    captcha_threshold: int = 3
    captcha_cooldown_hours: int = 48

    _captcha_count: int = field(default=0, init=False, repr=False)
    _disabled_until: float = field(default=0.0, init=False, repr=False)

    def wait(self) -> None:
        delay = random.uniform(self.page_delay_min, self.page_delay_max)
        time.sleep(delay)

    def action_wait(self) -> None:
        time.sleep(random.uniform(0.5, 3.0))

    @property
    def is_disabled(self) -> bool:
        return time.time() < self._disabled_until

    def record_captcha(self) -> bool:
        self._captcha_count += 1
        if self._captcha_count >= self.captcha_threshold:
            self._disabled_until = time.time() + self.captcha_cooldown_hours * 3600
            return True  # tripped circuit breaker
        return False

    def reset_captcha_count(self) -> None:
        self._captcha_count = 0


_limiters: dict[str, RateLimiter] = {}


def get_limiter(platform: str, **kwargs) -> RateLimiter:
    if platform not in _limiters:
        _limiters[platform] = RateLimiter(**kwargs)
    return _limiters[platform]
