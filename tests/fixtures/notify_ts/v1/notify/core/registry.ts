import { ChannelPort } from './ports';

export class ChannelRegistry {
    channels: { [name: string]: ChannelPort };
    register(name: string, channel: ChannelPort): void {
        this.channels[name] = channel;
    }
}
