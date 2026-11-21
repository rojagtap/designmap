from .ports import ChannelPort


class ChannelRegistry:
    channels: dict[str, ChannelPort]

    def register(self, name: str, channel: ChannelPort) -> None:
        self.channels[name] = channel
