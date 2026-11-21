package notify.adapters.chat;
import notify.core.ChannelPort;
class ChatAdapter implements ChannelPort { public void send(String message) { System.out.println(message); } }
