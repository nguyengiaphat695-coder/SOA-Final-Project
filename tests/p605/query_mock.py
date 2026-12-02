"""Local test-profile QueryDR fixture. Runs only in the isolated test stack."""
import asyncio
from dataclasses import dataclass, field
import os
from uuid import uuid4

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app import vnpay

SECRET = os.environ["VNPAY_HASH_SECRET"]
if not SECRET.startswith("TESTONLY"):
    raise RuntimeError("QueryDR mock requires a TESTONLY secret")

app = FastAPI()


class Scenario(BaseModel):
    fields: dict[str, str] = Field(default_factory=dict)
    signed: bool = True
    unsigned_error: bool = False
    delay: float = Field(default=0, ge=0, le=12)
    hold: bool = False


@dataclass
class Case:
    scenario: Scenario
    requests: int = 0
    last_ip: str | None = None
    release: asyncio.Event = field(default_factory=asyncio.Event)


cases: dict[str, Case] = {}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.put("/cases/{txn_ref}")
async def configure(txn_ref: str, scenario: Scenario):
    cases[txn_ref] = Case(scenario)
    return {"ok": True}


@app.get("/cases/{txn_ref}")
async def stats(txn_ref: str):
    case = cases.get(txn_ref)
    return {"requests": case.requests, "last_ip": case.last_ip} if case else {"requests": 0, "last_ip": None}


@app.post("/cases/{txn_ref}/release")
async def release(txn_ref: str):
    cases[txn_ref].release.set()
    return {"ok": True}


@app.post("/querydr")
async def query(body: dict[str, str]):
    txn_ref = body.get("vnp_TxnRef", "")
    case = cases.setdefault(txn_ref, Case(Scenario()))
    case.requests += 1
    case.last_ip = body.get("vnp_IpAddr")
    scenario = case.scenario
    if scenario.hold:
        await case.release.wait()
    await asyncio.sleep(scenario.delay)
    valid = vnpay.verify(vnpay.query_canonical(body, vnpay.QUERY_REQUEST), body.get("vnp_SecureHash", ""), SECRET)
    if valid and scenario.unsigned_error:
        return {"ResponseCode": "99", "Message": "Unexpected error"}
    reply = {"vnp_ResponseId": uuid4().hex, "vnp_Command": "querydr", "vnp_ResponseCode": "91" if valid else "97",
             "vnp_TmnCode": body.get("vnp_TmnCode", ""), "vnp_TxnRef": txn_ref}
    if valid:
        reply.update(scenario.fields)
    reply["vnp_SecureHash"] = vnpay.sign(vnpay.query_canonical(reply, vnpay.QUERY_RESPONSE), SECRET) if scenario.signed else "0" * 128
    return reply
