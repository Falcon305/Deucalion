from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy


@workflow.defn
class Investigation:
    @workflow.run
    async def run(self, key: int):
        await workflow.sleep(4)
        state = await workflow.execute_activity(
            "investigate",
            key,
            start_to_close_timeout=timedelta(minutes=3),
            schedule_to_close_timeout=timedelta(minutes=7),
            retry_policy=RetryPolicy(maximum_attempts=2),
        )
        while state in ("Review", "Approved"):
            await workflow.sleep(2)
            state = await workflow.execute_activity(
                "execute", key, start_to_close_timeout=timedelta(seconds=10)
            )
        while state == "Verifying":
            await workflow.sleep(5)
            state = await workflow.execute_activity(
                "verify", key, start_to_close_timeout=timedelta(seconds=10)
            )
        return state
