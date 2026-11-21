from ..core.ports import ChannelPort


class TokenRefresher:
    def refresh(self, token: str) -> str:
        return token


class PushAdapter(ChannelPort):
    refresher: TokenRefresher

    def __init__(self) -> None:
        self.refresher = TokenRefresher()

    def send(self, message: str) -> None:
        print(message)
