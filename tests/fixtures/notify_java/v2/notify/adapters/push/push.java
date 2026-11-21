package notify.adapters.push;
import notify.core.ChannelPort;
class TokenRefresher { String refresh(String token) { return token; } }
class PushAdapter implements ChannelPort {
    TokenRefresher refresher;
    PushAdapter() { refresher = new TokenRefresher(); }
    public void send(String message) { System.out.println(message); }
}
