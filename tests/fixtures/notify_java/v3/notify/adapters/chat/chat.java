package notify.adapters.chat;
import notify.core.ChannelPort;
import notify.core.RetryHook;
class ChatAdapter implements ChannelPort, RetryHook { public void send(String message) { System.out.println(message); } public void before_retry(int attempt) { System.out.println(attempt); } }
