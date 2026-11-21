package notify.core;
import notify.core.ChannelPort;
import notify.core.RetryHook;
class TokenRefresher { String refresh(String token) { return token; } }
class Executor {
    RetryHook retry_hook;
    Executor(RetryHook retry_hook) { this.retry_hook = retry_hook; }
    void execute(MissingJob job, ChannelPort channel) { channel.send(job.message); }
    void execute_with_retry(MissingJob job, RetryHook hook) { hook.before_retry(1); }
}
