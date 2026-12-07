"""Measure the CPU review-bucket pass with 10,000 preloaded synthetic rows on Windows."""

import argparse
import ctypes as ct
import threading
import time
from ctypes import wintypes as wt
from pathlib import Path
from uuid import UUID

from evaluate_stage44 import RULE, context, digest, load, write

from supportiq.knowledge_gap import review_buckets


class ProcessMemory(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("page_fault_count", wt.DWORD),
        ("peak_working_set", ct.c_size_t),
        ("working_set", ct.c_size_t),
        ("quota_peak_paged_pool", ct.c_size_t),
        ("quota_paged_pool", ct.c_size_t),
        ("quota_peak_nonpaged_pool", ct.c_size_t),
        ("quota_nonpaged_pool", ct.c_size_t),
        ("pagefile", ct.c_size_t),
        ("peak_pagefile", ct.c_size_t),
    ]


def memory_reader():
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wt.HANDLE
    handle = kernel.GetCurrentProcess()
    query = kernel.K32GetProcessMemoryInfo
    query.argtypes = [wt.HANDLE, ct.POINTER(ProcessMemory), wt.DWORD]
    query.restype = wt.BOOL

    def read():
        sample = ProcessMemory(size=ct.sizeof(ProcessMemory))
        if not query(handle, ct.byref(sample), sample.size):
            raise ct.WinError(ct.get_last_error())
        return sample.working_set, sample.peak_working_set

    return read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    rows, labels, freeze, fixture_digest = load()
    source = [rows[r.observation_id] for r in labels if r.split == "development"]
    owner, window = context(source[0].review_domain_id)
    fixture = []
    for i in range(freeze.performance_fixture_rows):
        row = source[i % len(source)]
        key = UUID(int=i + 1)
        feedback = row.feedback
        fixture.append(
            row.model_copy(
                update={
                    "observation_scope": key,
                    "observation": row.observation.model_copy(
                        update={"observation_id": key}
                    ),
                    "feedback": feedback.model_copy(
                        update={"feedback_id": key, "observation_id": key}
                    )
                    if feedback
                    else None,
                }
            )
        )

    read = memory_reader()
    start = threading.Event()
    stop = threading.Event()
    sampled = []

    def sample_loop():
        start.wait()
        while not stop.is_set():
            sampled.append(read()[0])
            stop.wait(0.002)

    sampler = threading.Thread(target=sample_loop)
    sampler.start()
    try:
        before, peak_before = read()
        tick = time.perf_counter()
        start.set()
        buckets = review_buckets(owner, window, fixture)
        elapsed = time.perf_counter() - tick
        after, peak_after = read()
    finally:
        start.set()
        stop.set()
        sampler.join()

    # Peak is a native lifetime high-water mark. Including it is conservative
    # even if the fixture preparation had a larger temporary working set.
    peak = max(before, after, peak_before, peak_after, *sampled)
    delta = (peak - before) / 2**20
    write(
        args.report,
        {
            "fixture_rows": len(fixture),
            "bucket_count": len(buckets),
            "seconds": elapsed,
            "additional_working_set_mib_upper_bound": delta,
            "working_set_before_mib": before / 2**20,
            "working_set_peak_mib": peak / 2**20,
            "sampled_intervals": len(sampled),
            "grouping_sha256": digest(RULE.read_bytes()),
            "dataset_freeze_sha256": fixture_digest,
            "passes": elapsed <= freeze.max_grouping_seconds
            and delta <= freeze.max_additional_memory_mib,
        },
    )


if __name__ == "__main__":
    main()
