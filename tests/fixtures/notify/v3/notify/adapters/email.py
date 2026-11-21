import json
from ..core.ports import ChannelPort
from ..core.hooks import RetryHook


class EmailAdapter(ChannelPort, RetryHook):
    def send(self, message: str) -> None:
        print(json.dumps(message))

    def before_retry(self, attempt: int) -> None:
        print(attempt)
