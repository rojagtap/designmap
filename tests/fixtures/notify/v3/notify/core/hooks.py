from typing import Protocol


class RetryHook(Protocol):
    def before_retry(self, attempt: int) -> None:
        ...
