import json
from ..core.ports import ChannelPort


class BackoffCalc:
    def delay(self, attempt: int) -> int:
        return 2 ** attempt


class EmailAdapter(ChannelPort):
    backoff: BackoffCalc

    def __init__(self) -> None:
        self.backoff = BackoffCalc()

    def send(self, message: str) -> None:
        print(json.dumps(message))
