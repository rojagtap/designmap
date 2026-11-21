import { ChannelPort } from '../core/ports';

export class TokenRefresher {
    refresh(token: string): string { return token; }
}

export class PushAdapter implements ChannelPort {
    refresher: TokenRefresher;
    constructor() { this.refresher = new TokenRefresher(); }
    send(message: string): void { console.log(message); }
}
