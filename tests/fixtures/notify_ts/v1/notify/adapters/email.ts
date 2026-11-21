import * as json from 'json';
import { ChannelPort } from '../core/ports';

export class BackoffCalc {
    delay(attempt: number): number { return 2 ** attempt; }
}

export class EmailAdapter implements ChannelPort {
    backoff: BackoffCalc;
    constructor() { this.backoff = new BackoffCalc(); }
    send(message: string): void { console.log(json.stringify(message)); }
}
