# Benchmarks

Run from the repo root, with the virtual environment active and the server running
in a second terminal (`uvicorn server.main:app --host 0.0.0.0 --port 8000`).

| Command | Measures | Output |
|---|---|---|
| `python -m bench.latency` | ack + delivery latency, JSON vs binary | `results/latency.csv` |
| `python -m bench.load_test --rate 0.2 --messages 5` | 10-200 clients, one message every ~5 s each: latency, throughput, lost, duplicates | `results/scaling.csv` |
| `python -m bench.load_test --rate 2 --clients 10 50 --out stress.csv` | overload: where the server's limit is | `results/stress.csv` |
| `python -m bench.protocol_compare` | bytes per message + encode/decode time | `results/protocol_sizes.csv`, `results/protocol_speed.csv` |
| `python -m bench.group_fanout` | group delivery time vs group size | `results/groups.csv` |
| `python -m bench.make_charts` | charts for the report | `docs/charts/*.png` |

A message only counts as lost if it never arrived live AND is missing after the
receiver reconnects and syncs (like a real phone after a dropped connection).

Benchmarks create users named `lat_*`, `load_*`, `grp*` (password `benchpass`).
Delete `chat.db` before the demo so they don't show up.

To measure over Wi-Fi instead of localhost, run the scripts on a second laptop:
`set BENCH_HOST=172.20.10.2:8000` (Windows) or `export BENCH_HOST=...` (Mac/Linux).