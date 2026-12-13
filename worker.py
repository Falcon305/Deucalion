import asyncio
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from operations import execute, investigate, verify
from workflow import Investigation


async def main(queue="deucalion", executor=execute):
    client = await Client.connect("localhost:17233")
    with ThreadPoolExecutor(8) as pool:
        await Worker(
            client,
            task_queue=queue,
            workflows=[Investigation],
            activities=[investigate, executor, verify],
            activity_executor=pool,
        ).run()


if __name__ == "__main__":
    asyncio.run(main())
