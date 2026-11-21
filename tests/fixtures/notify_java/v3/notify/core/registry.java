package notify.core;
import java.util.Map;
import notify.core.ChannelPort;
class ChannelRegistry {
    Map<String, ChannelPort> channels;
    void register(String name, ChannelPort channel) { channels.put(name, channel); }
}
