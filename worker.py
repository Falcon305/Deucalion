import asyncio
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from operations import execute, investigate, verify
from workflow import Investigation


async def main():
    client = await Client.connect("localhost:17233")
    with ThreadPoolExecutor(8) as pool:
        await Worker(
            client,
            task_queue="deucalion",
            workflows=[Investigation],
            activities=[investigate, execute, verify],
            activity_executor=pool,
        ).run()


if __name__ == "__main__":
    asyncio.run(main())
