import { ChannelPort } from './ports';

export class Executor {
    constructor() {}
    execute(job: MissingJob, channel: ChannelPort): void {
        channel.send(job.message);
    }
}
