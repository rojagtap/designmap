title: Add a retry callback contract
from: v2
to: v3
status: proposed
tradeoff: Callers now supply a retry hook to the executor.
claims: notify.core.hooks, notify.core.hooks.RetryHook, notify.core.hooks.RetryHook.before_retry, notify.core.executor.Executor, notify.core.executor.Executor.constructor, notify.core.executor.Executor.retry_hook, notify.core.executor.Executor.execute_with_retry, ed+:notify.core.executor|imports|notify.core.hooks.RetryHook

RetryHook gives delivery implementations an explicit callback before retrying. Executor accepts the hook and exposes a retry entry point.
