package notify.core;
import notify.core.Executor;
import notify.core.ChannelRegistry;
class Dispatcher {
    Executor executor;
    ChannelRegistry registry;
    Dispatcher() { executor = new Executor(); registry = new ChannelRegistry(); }
    void dispatch(MissingJob job) { executor.execute(job, registry.channels.get(job.channel)); }
}
