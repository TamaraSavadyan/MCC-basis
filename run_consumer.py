import asyncio

from app.broker import handlers  # noqa: F401
from app.broker.consumer import app

if __name__ == "__main__":
    asyncio.run(app.run())
