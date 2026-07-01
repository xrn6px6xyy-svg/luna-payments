import asyncio
import logging

from faststream import FastStream

import app.messaging.consumer
from app.messaging.broker import broker, setup_topology
from app.messaging.relay import run_outbox_relay

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastStream(broker)

_stop = asyncio.Event()
_relay_task: asyncio.Task | None = None


@app.after_startup
async def _on_startup() -> None:
    await setup_topology()
    global _relay_task
    _relay_task = asyncio.create_task(run_outbox_relay(_stop))


@app.on_shutdown
async def _on_shutdown() -> None:
    _stop.set()
    if _relay_task is not None:
        await _relay_task


if __name__ == "__main__":
    asyncio.run(app.run())
