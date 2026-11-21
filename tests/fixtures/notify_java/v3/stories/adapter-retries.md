title: Use the shared retry contract
from: v2
to: v3
status: proposed
tradeoff: Retry policy replaces the email-only delay helper.
claims: notify.adapters.email.email, notify.adapters.email.EmailAdapter, notify.adapters.email.EmailAdapter.<init>, notify.adapters.email.EmailAdapter.backoff, notify.adapters.email.EmailAdapter.before_retry, notify.adapters.email.BackoffCalc, notify.adapters.email.BackoffCalc.delay, notify.adapters.chat.chat, notify.adapters.chat.ChatAdapter, notify.adapters.chat.ChatAdapter.before_retry

Email and chat implement RetryHook. BackoffCalc and the backoff field are removed.
