"""Bounded retry with backoff for work that can fail transiently (ARCH-32).

Only errors that raise RetryableError are retried; anything else fails at once. The attempt function must
be safe to run again: do its writes in one transaction that is rolled back when it raises, or key them
with an Idempotency-Key (archmind.idempotency), so a retry cannot leave a duplicate result. A success
returns straight away and is never run a second time."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from archmind.obs import metrics

log = logging.getLogger("archmind.retry")


class RetryableError(Exception):
    """A failure that may succeed if tried again (timeout, lock conflict, upstream 503)."""


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3  # total tries, including the first
    base_delay: float = 0.5
    factor: float = 2.0
    max_delay: float = 10.0

    def delay(self, attempt: int) -> float:
        """Seconds to wait after the given failed attempt (1-based)."""
        return min(self.max_delay, self.base_delay * self.factor ** (attempt - 1))


def run_with_retry[T](
    name: str,
    attempt_fn: Callable[[int], T],
    policy: RetryPolicy = RetryPolicy(),  # noqa: B008 (frozen, safe to share)
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    metrics.job_state("started")
    for attempt in range(1, policy.max_attempts + 1):
        try:
            result = attempt_fn(attempt)
        except RetryableError as e:
            if attempt == policy.max_attempts:
                log.error("%s failed after %d attempts: %s", name, attempt, e)
                metrics.job_state("failed")
                raise
            wait = policy.delay(attempt)
            log.warning("%s attempt %d failed, retrying in %.1fs: %s", name, attempt, wait, e)
            metrics.job_state("retrying")
            sleep(wait)
        except Exception as e:
            log.error("%s failed with a non-retryable error: %s", name, type(e).__name__)
            metrics.job_state("failed")
            raise
        else:
            metrics.job_state("succeeded")
            return result
    raise AssertionError("max_attempts must be at least 1")  # pragma: no cover
