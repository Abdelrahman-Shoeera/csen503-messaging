"""Metric 1: message latency, one message at a time, for each protocol.

Owner: Abdelrahman Shoeera

Two scripted phones in this process: A sends N messages to B, one after another.
  - ack round trip : A sends -> server saves it -> A gets the ack
  - delivery       : A sends -> server -> B receives it (the latency a user sees)
Both ends live in the same process, so one clock measures both: no clock sync needed.

    python -m bench.latency            # 500 messages per protocol
    python -m bench.latency -n 200
"""
import argparse
import asyncio

from bench.common import BenchClient, get_tokens, summarize, write_csv


async def measure(proto: str, n: int) -> dict:
    tok_a, tok_b = get_tokens([f"lat_{proto}_a", f"lat_{proto}_b"])
    a = BenchClient(f"lat_{proto}_a", tok_a, proto)
    b = BenchClient(f"lat_{proto}_b", tok_b, proto)
    await a.connect()
    await b.connect()

    arrived: dict[str, asyncio.Future] = {}
    loop = asyncio.get_running_loop()

    def on_deliver(msg, now):
        fut = arrived.get(msg["msg_id"])
        if fut and not fut.done():
            fut.set_result(now)
    b.on_deliver = on_deliver

    ack_ms, delivery_ms = [], []
    for i in range(n):
        msg_id, sent_at, acked = await a.send(b.username, f"latency test {i}")
        arrived[msg_id] = loop.create_future()        # registered before the reply can arrive
        ack_at = await asyncio.wait_for(acked, 5)
        got_at = await asyncio.wait_for(arrived[msg_id], 5)
        ack_ms.append((ack_at - sent_at) * 1000)
        delivery_ms.append((got_at - sent_at) * 1000)
        await asyncio.sleep(0.005)                     # don't overlap messages

    await a.close()
    await b.close()
    return {"ack": summarize(ack_ms), "delivery": summarize(delivery_ms)}


async def main(n: int):
    rows = []
    for proto in ("json", "bin"):
        result = await measure(proto, n)
        for kind, stats in result.items():
            rows.append({"protocol": proto, "measure": kind, **stats})
            print(f"{proto:<4} {kind:<9} mean {stats['mean_ms']:>7.2f} ms   "
                  f"p95 {stats['p95_ms']:>7.2f} ms   max {stats['max_ms']:>7.2f} ms")
    write_csv("latency.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", type=int, default=500, help="messages per protocol")
    asyncio.run(main(parser.parse_args().n))