# RepoLens v2.0.0 — Reproducible Benchmarks

Measured locally using [`scripts/benchmark.py`](../scripts/benchmark.py):

```bash
python scripts/benchmark.py
```

## Environment
- **Runtime:** Python `3.13.17` (Windows x64, zero external dependencies)

## Results

| Repository | Files | Code LOC | Scan | Coupling/Cycles | Clone Detection | HTML v2 | SARIF 2.1.0 | Total | Throughput |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `repolens` | 46 | 4,732 | 852.0 ms | 0.78 ms | 66.9 ms | 2.42 ms | 0.31 ms | **922.5 ms** | **5,554 LOC/s** |
| `sentinel-ops` | 136 | 10,307 | 1,214.8 ms | 3.37 ms | 232.1 ms | 3.26 ms | 0.26 ms | **1,453.9 ms** | **8,484 LOC/s** |

- **Cycles detected:** `0` on `repolens`, `0` on `sentinel-ops`
- **Duplication:** `0.0%` on `repolens`, `0.3%` on `sentinel-ops`
