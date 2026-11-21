package notify.adapters.email;
import notify.core.ChannelPort;
import java.util.Objects;
class BackoffCalc { int delay(int attempt) { return 1 << attempt; } }
class EmailAdapter implements ChannelPort {
    BackoffCalc backoff;
    EmailAdapter() { backoff = new BackoffCalc(); }
    public void send(String message) { System.out.println(Objects.toString(message)); }
}
