export interface RetryHook {
    before_retry(attempt: number): void;
}
