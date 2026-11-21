package notify.core;
import notify.core.ChannelPort;
class Executor {
    Executor() {}
    void execute(MissingJob job, ChannelPort channel) { channel.send(job.message); }
}
