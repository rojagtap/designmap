from ..core.ports import ChannelPort
from ..core.hooks import RetryHook


class ChatAdapter(ChannelPort, RetryHook):
    def send(self, message: str) -> None:
        print(message)

    def before_retry(self, attempt: int) -> None:
        print(attempt)
