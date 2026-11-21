import { ChannelPort } from '../core/ports';

export class ChatAdapter implements ChannelPort {
    send(message: string): void { console.log(message); }
}
