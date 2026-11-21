import { Executor } from './executor';
import { ChannelRegistry } from './registry';

export class Dispatcher {
    executor: Executor;
    registry: ChannelRegistry;
    constructor() {
        this.executor = new Executor();
        this.registry = new ChannelRegistry();
    }
    dispatch(job: MissingJob): void {
        this.executor.execute(job, this.registry.channels[job.channel]);
    }
}
