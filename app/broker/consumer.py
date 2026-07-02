from faststream import FastStream

from app.broker import handlers  # noqa: F401
from app.broker.setup import broker

app = FastStream(broker)
