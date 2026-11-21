from .executor import Executor
from .registry import ChannelRegistry


class Dispatcher:
    executor: Executor
    registry: ChannelRegistry

    def __init__(self) -> None:
        self.executor = Executor()
        self.registry = ChannelRegistry()

    def dispatch(self, job: "MissingJob") -> None:
        self.executor.execute(job, self.registry.channels[job.channel])
