import { ChannelPort } from '../core/ports';
import { TokenRefresher } from '../core/executor';

export class PushAdapter implements ChannelPort {
    refresher: TokenRefresher;
    constructor() { this.refresher = new TokenRefresher(); }
    send(message: string): void { console.log(message); }
}
