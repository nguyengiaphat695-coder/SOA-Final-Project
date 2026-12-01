"""Auth outbox worker as a separate OS process that dies right after the HTTP delivery and before recording it
(os._exit: no cleanup, like a killed container). Same routes and caller identity as auth-service.

Env: OUTBOX_DB_URL (asyncpg URL of the test stack's auth_db), NOTIFICATION_URL, INTERNAL_SERVICE_TOKEN, LEASE (seconds).
"""
import asyncio
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "shared"))

from sqlalchemy.ext.asyncio import create_async_engine          # noqa: E402

from bookstore_shared.contracts import OUTBOX_SEND               # noqa: E402
from bookstore_shared.http_client import InternalClient          # noqa: E402
from bookstore_shared.outbox import HttpEventSender, OutboxWorker  # noqa: E402

E = os.environ
ROUTES = {("notification", "NOTIFICATION_REQUEST"): ("POST", "/internal/notifications"),
          ("notification", "NOTIFICATION_CANCEL"): ("POST", "/internal/notifications/cancel")}


def crash(_ev):
    print("CRASH after_send", flush=True)
    os._exit(3)


async def main():
    engine = create_async_engine(E["OUTBOX_DB_URL"])
    client = InternalClient("auth-service", E["INTERNAL_SERVICE_TOKEN"])
    sender = HttpEventSender(client, {"notification": E["NOTIFICATION_URL"]}, ROUTES, contract=OUTBOX_SEND)
    worker = OutboxWorker(engine, sender, lease_s=float(E.get("LEASE", "6")), batch_size=1, send_timeout_s=OUTBOX_SEND.timeout_s,
                          hooks={"after_send": crash})
    for _ in range(100):
        stats = await worker.run_once()
        if stats["claimed"]:
            break
        await asyncio.sleep(0.1)
    print("NOTHING CLAIMED", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
