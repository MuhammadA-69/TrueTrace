# Benchmarks

## Chunked large-file path

Measured on 29 August 2026 using:

```bash
python scripts/benchmark_large_file.py --size-gb 2 --max-memory-mb 150
```

| Measure | Result |
|---|---:|
| Generated input | 2.0 GiB |
| Chunk size | 8 MiB |
| Chunks processed | 256 |
| Elapsed time | 44.474 seconds |
| Throughput | 46.05 MiB/s |
| Baseline working set | 22.16 MiB |
| Peak working set | 47.45 MiB |
| Incremental peak | 25.29 MiB |
| Required memory ceiling | 150 MiB |
| Result | Pass |

The source is generated as a stream and the encrypted output is sent to the operating system's null sink. This demonstrates bounded-memory hashing and encryption, not storage-device throughput. Before submission, repeat the test on the presentation laptop and separately time a real large file on the storage device used for the demo.

The challenge cites phone extractions exceeding 100 GB. The pipeline has no input-size-dependent memory allocation: memory is bounded by the configured chunk size and cryptographic working buffers. A 2 GiB executable test is used because it is large enough to expose accidental whole-file buffering while remaining repeatable on an ordinary laptop.

