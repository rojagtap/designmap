from .ports import ChannelPort


class Executor:
    def __init__(self) -> None:
        pass

    def execute(self, job: "MissingJob", channel: ChannelPort) -> None:
        channel.send(job.message)
