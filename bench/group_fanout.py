"""Metric 4 (extra feature): group chat delivery time vs group size.

Owner: Selim Ramzy

For each group size (default 3, 5, 10, 20): one member sends N messages, one at a
time, to the group. Members are a JSON/binary mix. For every message we measure:
  - first member : time until the FIRST other member receives it
  - last member  : time until EVERY other member has it (what "delivered to the group" means)
Compared with a direct chat (size 2), this shows the cost of the fan-out.

    python -m bench.group_fanout
    python -m bench.group_fanout --sizes 3 10 --messages 50
"""
import argparse
import asyncio

from bench.common import BenchClient, create_group, get_tokens, summarize, write_csv


async def run_once(size: int, n: int) -> dict:
    names = [f"grp{size}_{i}" for i in range(size)]
    tokens = get_tokens(names)
    members = [BenchClient(nm, t, "json" if i % 2 == 0 else "bin")
               for i, (nm, t) in enumerate(zip(names, tokens))]
    sender, others = members[0], members[1:]

    # size 2 = a normal direct chat, for comparison; 3+ = a real group
    target = names[1] if size == 2 else create_group(tokens[0], f"bench {size}", names[1:])

    arrivals: dict[str, list[float]] = {}
    done: dict[str, asyncio.Event] = {}

    def on_deliver(msg, now):
        times = arrivals.setdefault(msg["msg_id"], [])
        times.append(now)
        if len(times) == len(others) and msg["msg_id"] in done:
            done[msg["msg_id"]].set()
    for m in others:
        m.on_deliver = on_deliver

    await asyncio.gather(*(m.connect() for m in members))

    first_ms, last_ms = [], []
    for i in range(n):
        msg_id, sent_at, acked = await sender.send(target, f"group test {i}")
        done[msg_id] = asyncio.Event()
        if len(arrivals.get(msg_id, [])) == len(others):
            done[msg_id].set()
        await asyncio.wait_for(done[msg_id].wait(), 5)
        await acked
        times = sorted(arrivals[msg_id])
        first_ms.append((times[0] - sent_at) * 1000)
        last_ms.append((times[-1] - sent_at) * 1000)
        await asyncio.sleep(0.005)

    await asyncio.gather(*(m.close() for m in members))
    first, last = summarize(first_ms), summarize(last_ms)
    return {"group_size": size, "messages": n,
            "first_mean_ms": first["mean_ms"], "first_p95_ms": first["p95_ms"],
            "last_mean_ms": last["mean_ms"], "last_p95_ms": last["p95_ms"]}


async def main(sizes: list[int], n: int):
    rows = []
    for size in sizes:
        row = await run_once(size, n)
        rows.append(row)
        print(f"size {size:>3}: first member {row['first_mean_ms']:6.2f} ms   "
              f"all members {row['last_mean_ms']:6.2f} ms (p95 {row['last_p95_ms']:6.2f})")
    write_csv("groups.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=[2, 3, 5, 10, 20])
    parser.add_argument("--messages", type=int, default=100)
    args = parser.parse_args()
    asyncio.run(main(args.sizes, args.messages))   