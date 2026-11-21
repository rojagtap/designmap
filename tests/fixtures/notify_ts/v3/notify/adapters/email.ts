import { ChannelPort } from '../core/ports';
import { RetryHook } from '../core/hooks';

export class EmailAdapter implements ChannelPort, RetryHook {
    send(message: string): void { console.log(message); }
    before_retry(attempt: number): void { console.log(attempt); }
}
