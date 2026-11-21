package notify.adapters.push;
import notify.core.ChannelPort;
import notify.core.TokenRefresher;
class PushAdapter implements ChannelPort {
    TokenRefresher refresher;
    PushAdapter() { refresher = new TokenRefresher(); }
    public void send(String message) { System.out.println(message); }
}
