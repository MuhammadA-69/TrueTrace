from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truetrace.storage import encrypt_stream


def current_rss_mb() -> float:
    if sys.platform == "win32":
        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.WinDLL("kernel32.dll")
        psapi = ctypes.WinDLL("psapi.dll")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        handle = kernel32.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise ctypes.WinError()
        return counters.WorkingSetSize / (1024 * 1024)
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / 1024 if sys.platform != "darwin" else value / (1024 * 1024)


class GeneratedStream:
    def __init__(self, size_bytes: int):
        self.remaining = size_bytes
        self.peak_rss_mb = current_rss_mb()

    def read(self, requested: int) -> bytes:
        if not self.remaining:
            return b""
        size = min(requested, self.remaining)
        block = b"T" * size
        self.remaining -= size
        self.peak_rss_mb = max(self.peak_rss_mb, current_rss_mb())
        return block


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the chunked encryption pipeline against a generated large file.")
    parser.add_argument("--size-gb", type=float, default=2.0, help="Generated input size in GiB (default: 2)")
    parser.add_argument("--max-memory-mb", type=float, default=150.0, help="Required working-set ceiling")
    arguments = parser.parse_args()
    size_bytes = int(arguments.size_gb * 1024**3)
    stream = GeneratedStream(size_bytes)
    baseline = current_rss_mb()
    started = time.perf_counter()
    result = encrypt_stream(stream, Path(os.devnull), "large-file-benchmark", 8 * 1024 * 1024)
    elapsed = time.perf_counter() - started
    peak_delta = max(0.0, stream.peak_rss_mb - baseline)
    report = {
        "input_gib": round(size_bytes / 1024**3, 3),
        "elapsed_seconds": round(elapsed, 3),
        "throughput_mib_per_second": round((size_bytes / 1024**2) / elapsed, 2),
        "baseline_rss_mb": round(baseline, 2),
        "peak_rss_mb": round(stream.peak_rss_mb, 2),
        "peak_delta_mb": round(peak_delta, 2),
        "memory_ceiling_mb": arguments.max_memory_mb,
        "memory_pass": peak_delta <= arguments.max_memory_mb,
        "sha256": result.hashes.sha256,
        "chunks": len(result.hashes.chunk_hashes),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["memory_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
