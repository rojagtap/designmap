title: Use the shared retry contract in email and chat
from: v2
to: v3
status: proposed
tradeoff: Retry policy moves out of the email-only delay helper.
claims: notify.adapters.email, notify.adapters.email.EmailAdapter, notify.adapters.email.EmailAdapter.constructor, notify.adapters.email.EmailAdapter.backoff, notify.adapters.email.EmailAdapter.before_retry, notify.adapters.email.BackoffCalc, notify.adapters.email.BackoffCalc.delay, notify.adapters.chat, notify.adapters.chat.ChatAdapter, notify.adapters.chat.ChatAdapter.before_retry

Email and chat implement RetryHook. The email-only BackoffCalc and its owning adapter's backoff member are removed.
