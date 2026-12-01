"""Synchronous call contracts S1–S9 (MICROSERVICES_ARCHITECTURE.md section 5, communication matrix).

Asynchronous flows A1–A6 go through the outbox (bookstore_shared.outbox), whose HTTP timeout is OUTBOX_SEND.
"""
from .http_client import Contract

S1_BOOK_LOOKUP = Contract("S1 order->catalog books lookup", 2.0, retries=1, backoff_s=(0.2,), idempotent=True)
S2_RESERVE_STOCK = Contract("S2 order->catalog reserve (same order_id)", 3.0, retries=2, backoff_s=(0.2, 0.4), idempotent=True)
S3_SHIPPING_QUOTE = Contract("S3 order->shipping quote", 2.0, retries=1, backoff_s=(0.2,), idempotent=True)
S4_CREATE_ATTEMPT = Contract("S4 order->payment create attempt", 5.0)                 # customer clicks again
S5_RECONCILE = Contract("S5 order->payment reconcile", 10.0)                           # next worker cycle
S6_REVIEW_ELIGIBILITY = Contract("S6 catalog->order review eligibility", 2.0)
S7_HANDOVER = Contract("S7 shipping->order handover", 3.0)                             # admin clicks again
S8_SHIPPING_EVENT = Contract("S8 shipping->order shipping event", 3.0)
S9_CHECKOUT_PROFILE = Contract("S9 order->auth checkout profile", 2.0, retries=1, backoff_s=(0.2,), idempotent=True)
OUTBOX_SEND = Contract("outbox delivery (A1–A6)", 5.0)                                 # retried by the outbox, not here

ALL = {c.name.split()[0]: c for c in (S1_BOOK_LOOKUP, S2_RESERVE_STOCK, S3_SHIPPING_QUOTE, S4_CREATE_ATTEMPT, S5_RECONCILE,
                                      S6_REVIEW_ELIGIBILITY, S7_HANDOVER, S8_SHIPPING_EVENT, S9_CHECKOUT_PROFILE)}
