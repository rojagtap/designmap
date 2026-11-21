from .ports import ChannelPort
from .hooks import RetryHook


class TokenRefresher:
    def refresh(self, token: str) -> str:
        return token


class Executor:
    retry_hook: RetryHook

    def __init__(self, retry_hook: RetryHook) -> None:
        self.retry_hook = retry_hook

    def execute(self, job: "MissingJob", channel: ChannelPort) -> None:
        channel.send(job.message)

    def execute_with_retry(self, job: "MissingJob", hook: RetryHook) -> None:
        hook.before_retry(1)
