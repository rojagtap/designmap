import { ChannelPort } from './ports';
import { RetryHook } from './hooks';

export class TokenRefresher {
    refresh(token: string): string { return token; }
}

export class Executor {
    retry_hook: RetryHook;
    constructor(retry_hook: RetryHook) { this.retry_hook = retry_hook; }
    execute(job: MissingJob, channel: ChannelPort): void { channel.send(job.message); }
    execute_with_retry(job: MissingJob, hook: RetryHook): void { hook.before_retry(1); }
}
