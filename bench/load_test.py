"""Metric 2: scalability. Many phones chatting at once.

Owner: Abdelrahman Shoeera

For each client count (default 10, 50, 100, 200): half the clients use JSON, half
binary. Clients are paired (0<->1, 2<->3, ...); each sends M messages to its partner
at about R messages per second (random gaps, so they don't all send at once).
We record:
  - delivery latency (mean, p95) under load
  - throughput (messages delivered per second)
  - lost and duplicated messages (must both be 0)
Under heavy overload a connection can drop (keep-alive timeout). Like a real phone,
we then reconnect and sync: a message only counts as LOST if it never arrived live
AND is not in the synced history either.

    python -m bench.load_test                       # realistic: 2 msg/s per client
    python -m bench.load_test --rate 50             # stress: find the server's limit
    python -m bench.load_test --clients 10 50 --messages 10
"""
import argparse
import asyncio
import random
import time
from collections import Counter

from bench.common import BenchClient, get_tokens, summarize, write_csv


async def run_once(n_clients: int, per_client: int, rate: float) -> dict:
    names = [f"load_{i}" for i in range(n_clients)]
    tokens = get_tokens(names)
    clients = [BenchClient(n, t, "json" if i % 2 == 0 else "bin")
               for i, (n, t) in enumerate(zip(names, tokens))]

    sent_at: dict[str, float] = {}
    recipient: dict[str, str] = {}
    first_arrival: dict[str, float] = {}
    arrivals = Counter()

    def on_deliver(msg, now):
        arrivals[msg["msg_id"]] += 1
        first_arrival.setdefault(msg["msg_id"], now)
    for c in clients:
        c.on_deliver = on_deliver

    await asyncio.gather(*(c.connect() for c in clients))

    async def chat(client: BenchClient, partner: str):
        for k in range(per_client):
            msg_id, t, _ = await client.send(partner, f"load {k}")
            sent_at[msg_id] = t
            recipient[msg_id] = partner
            await asyncio.sleep(random.uniform(0.5, 1.5) / rate)   # average gap = 1/rate

    start = time.perf_counter()
    await asyncio.gather(*(chat(c, names[i ^ 1]) for i, c in enumerate(clients)))

    # Wait for the last deliveries. Keep waiting as long as messages are still
    # arriving (the server may be behind under heavy load). Only if NOTHING new
    # arrives for 5 s do we stop: whatever is missing then is really lost.
    last_count, last_progress = -1, time.perf_counter()
    while len(first_arrival) < len(sent_at):
        if len(first_arrival) != last_count:
            last_count, last_progress = len(first_arrival), time.perf_counter()
        elif time.perf_counter() - last_progress > 5:
            break
        await asyncio.sleep(0.05)
    end = max(first_arrival.values(), default=start)

    await asyncio.gather(*(c.close() for c in clients))

    # Messages that never arrived live: reconnect each affected user and sync.
    missing = set(sent_at) - set(first_arrival)
    recovered = set()
    for name in sorted({recipient[m] for m in missing}):
        phone = BenchClient(name, tokens[names.index(name)], "json")
        await phone.connect()
        recovered |= {m["msg_id"] for m in await phone.sync()} & missing
        await phone.close()

    latencies = [(first_arrival[m] - sent_at[m]) * 1000 for m in sent_at if m in first_arrival]
    stats = summarize(latencies)
    return {
        "clients": n_clients,
        "offered_msgs_per_s": round(n_clients * rate, 1),
        "messages_sent": len(sent_at),
        "delivered_live": len(first_arrival),
        "recovered_by_sync": len(recovered),
        "lost": len(missing - recovered),
        "duplicates": sum(c - 1 for c in arrivals.values() if c > 1),
        "throughput_msgs_per_s": round(len(first_arrival) / (end - start), 1),
        "mean_ms": stats["mean_ms"],
        "p95_ms": stats["p95_ms"],
        "max_ms": stats["max_ms"],
    }


async def main(client_counts: list[int], per_client: int, rate: float, out: str):
    rows = []
    for n in client_counts:
        if n % 2:
            n += 1                                   # clients come in pairs
        row = await run_once(n, per_client, rate)
        rows.append(row)
        print(f"{row['clients']:>4} clients  sent {row['messages_sent']:>5}  "
              f"synced {row['recovered_by_sync']}  lost {row['lost']}  "
              f"dup {row['duplicates']}  {row['throughput_msgs_per_s']:>7.1f} msg/s  "
              f"mean {row['mean_ms']:>7.2f} ms  p95 {row['p95_ms']:>7.2f} ms")
    write_csv(out, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--clients", type=int, nargs="+", default=[10, 50, 100, 200])
    parser.add_argument("--messages", type=int, default=20, help="messages per client")
    parser.add_argument("--rate", type=float, default=2, help="messages per second per client")
    parser.add_argument("--out", default="scaling.csv", help="CSV file name in bench/results/")
    args = parser.parse_args()
    asyncio.run(main(args.clients, args.messages, args.rate, args.out))