from ..core.ports import ChannelPort


class ChatAdapter(ChannelPort):
    def send(self, message: str) -> None:
        print(message)
