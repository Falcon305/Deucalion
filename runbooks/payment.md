# Payment authorization timeouts

When checkout fails during payment authorization, compare the failed request count with a payment.authorize trace from the same incident. An upstream timeout on that span identifies the failing dependency. An aggregate error spike alone cannot locate it.

Compare the error rates for both checkout versions before recommending a rollback. Failures on both versions weaken the case for a new deployment regression.
