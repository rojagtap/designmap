from ..core.ports import ChannelPort
from ..core.executor import TokenRefresher


class PushAdapter(ChannelPort):
    refresher: TokenRefresher

    def __init__(self) -> None:
        self.refresher = TokenRefresher()

    def send(self, message: str) -> None:
        print(message)
