package notify.adapters.email;
import notify.core.ChannelPort;
import notify.core.RetryHook;
import java.util.Objects;
class EmailAdapter implements ChannelPort, RetryHook {
    public void send(String message) { System.out.println(Objects.toString(message)); }
    public void before_retry(int attempt) { System.out.println(attempt); }
}
