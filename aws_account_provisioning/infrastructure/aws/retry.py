import random
import time
from functools import wraps
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aws_account_provisioning.application.config import RetryConfig

RETRYABLE_ERROR_CODES = frozenset(
    {
        "ThrottlingException",
        "ServiceUnavailableException",
        "RequestLimitExceeded",
        "TooManyRequestsException",
        "InternalFailure",
    }
)


def _is_retryable(exc: Exception) -> bool:
    error = getattr(exc, "response", {})
    if callable(getattr(error, "get", None)):
        code = error.get("Error", {}).get("Code", "")
    else:
        code = ""
    return code in RETRYABLE_ERROR_CODES


def with_retry(retry_config: "RetryConfig"):
    """Exponential backoff with full jitter: delay = random(0, min(max_delay, base * 2^attempt))"""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last_exc: Exception = RuntimeError("No attempts made")
            for attempt in range(retry_config.max_attempts):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if not _is_retryable(exc):
                        raise
                    last_exc = exc
                    cap = min(
                        retry_config.max_delay_seconds,
                        retry_config.base_delay_seconds * (2**attempt),
                    )
                    time.sleep(random.uniform(0, cap))
            raise last_exc

        return wrapper

    return decorator
