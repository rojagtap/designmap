from typing import Protocol
from abc import abstractmethod


class ChannelPort(Protocol):
    @abstractmethod
    def send(self, message: str) -> None:
        ...
