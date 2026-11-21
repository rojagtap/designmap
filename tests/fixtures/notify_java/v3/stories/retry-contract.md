title: Add a retry callback contract
from: v2
to: v3
status: proposed
tradeoff: Callers supply a retry hook.
claims: notify.core.hooks, notify.core.RetryHook, notify.core.RetryHook.before_retry, notify.core.Executor, notify.core.Executor.<init>, notify.core.Executor.retry_hook, notify.core.Executor.execute_with_retry, ed+:notify.core.executor|imports|notify.core.RetryHook

RetryHook defines a callback before retry. Executor accepts it and adds a retry entry point.
