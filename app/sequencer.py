"""Ordering + idempotency per night (PS §6, §6.2, §8.4).

Every accepted event goes into the night's buffer keyed by seq; one drain coroutine per night processes
seq next_seq, next_seq+1, ... strictly in order. A request waits on its own future until its seq was
processed (or answers immediately for duplicates/stale/mismatch).

Gap timeout: when next_seq is missing but later seqs are buffered, the gap was "noticed" when the first of
those later events arrived. Once gap_timeout_ms has passed since then, every missing seq below the smallest
buffered seq is given up and processing continues. A given-up seq that arrives later gets 409 STALE_SEQ.

Duplicates: same seq + same payload -> exactly the stored first response (also 422s); a duplicate of a
buffered, not yet processed event waits for the same result. Payload comparison ignores received_at
(the bank's receive time differs per delivery and no rule or step uses it, PS §7.2).
"""
import asyncio
import json
import logging
import time

log = logging.getLogger("nightwatch.seq")

STALE = (409, {"error": "STALE_SEQ"})
MISMATCH = (409, {"error": "PAYLOAD_MISMATCH"})


def fingerprint(ev):
    return json.dumps({k: v for k, v in ev.items() if k != "received_at"}, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)


class Pending:
    __slots__ = ("event", "fp", "future", "arrived", "prepared")

    def __init__(self, event, fp, future, arrived, prepared=None):
        self.event, self.fp, self.future, self.arrived = event, fp, future, arrived
        self.prepared = prepared      # e.g. the rules compile task started at arrival


class Sequencer:
    def __init__(self, night):
        self.night = night
        self.next_seq = 1
        self.store = {}          # seq -> (fp, status, body)
        self.buffer = {}         # seq -> Pending
        self.draining = False
        self.timer = None
        self.last_activity = time.monotonic()

    async def submit(self, ev):
        self.last_activity = time.monotonic()
        seq = ev["seq"]
        fp = fingerprint(ev)
        if seq in self.store:
            old_fp, status, body = self.store[seq]
            return (status, body) if fp == old_fp else MISMATCH
        if seq in self.buffer:
            p = self.buffer[seq]
            if p.fp != fp:
                return MISMATCH
            return await asyncio.shield(p.future)
        if seq < self.next_seq:
            return STALE
        loop = asyncio.get_running_loop()
        p = Pending(ev, fp, loop.create_future(), loop.time(), self.night.prepare(ev))
        self.buffer[seq] = p
        self._kick()
        return await asyncio.shield(p.future)

    # ------------------------------------------------------------------ internals
    def _kick(self):
        if not self.draining:
            if self.next_seq in self.buffer:
                self.draining = True
                asyncio.ensure_future(self._drain())
            else:
                self._arm_timer()

    async def _drain(self):
        try:
            while self.next_seq in self.buffer:
                # keep the entry in the buffer while it is processed, so a duplicate arriving meanwhile
                # (e.g. during a rules compile) waits on the same future instead of being queued again
                seq = self.next_seq
                p = self.buffer[seq]
                try:
                    status, body = await self.night.process(p.event, p.prepared)
                except Exception:  # noqa: BLE001  never let one event kill the night
                    log.exception("processing failed seq=%s", seq)
                    status, body = 200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [],
                                         "actions": []}
                self.store[seq] = (p.fp, status, body)
                del self.buffer[seq]
                self.next_seq = seq + 1
                if not p.future.done():
                    p.future.set_result((status, body))
        finally:
            self.draining = False
        if self.buffer:
            self._arm_timer()

    def _arm_timer(self):
        if self.timer is not None or not self.buffer or self.draining:
            return
        loop = asyncio.get_running_loop()
        noticed = min(p.arrived for p in self.buffer.values())
        self.timer = loop.call_at(noticed + self.night.gap_timeout_s, self._on_timer)

    def _on_timer(self):
        self.timer = None
        if self.draining or not self.buffer or self.next_seq in self.buffer:
            self._kick()
            return
        loop = asyncio.get_running_loop()
        noticed = min(p.arrived for p in self.buffer.values())
        if loop.time() + 0.001 < noticed + self.night.gap_timeout_s:
            self._arm_timer()
            return
        first = min(self.buffer)
        if first <= self.next_seq:      # defensive: never move backwards
            self._kick()
            return
        log.info("session %s: giving up seqs %s..%s", self.night.session_id, self.next_seq, first - 1)
        self.next_seq = first            # every missing seq below `first` is given up
        self._kick()
