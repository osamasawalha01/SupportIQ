"""Stream local Windows PDH readings with native per-counter status and raw values."""

import argparse
import json
import time
from datetime import UTC, datetime, timedelta, tzinfo

PDH_FMT_DOUBLE = 0x200
FILETIME_EPOCH = datetime(1601, 1, 1)


def local_filetime_to_utc(ticks: int, local_zone: tzinfo | None = None) -> datetime:
    """Decode PDH's local FILETIME using the host's time zone unless one is supplied."""
    local = FILETIME_EPOCH + timedelta(microseconds=ticks // 10)
    if local_zone is not None:
        local = local.replace(tzinfo=local_zone)
    return local.astimezone(UTC)


def _code(value: int) -> str:
    return f"0x{value & 0xFFFFFFFF:08X}"


def windows_frames(paths: list[str], count: int):
    import ctypes as c
    from ctypes import wintypes as w

    class Raw(c.Structure):
        _fields_ = [
            ("status", w.DWORD),
            ("timestamp", w.FILETIME),
            ("first", c.c_int64),
            ("second", c.c_int64),
            ("multi_count", w.DWORD),
        ]

    class Formatted(c.Structure):
        # The selected union member is double (PDH_FMT_DOUBLE).
        _fields_ = [("status", w.DWORD), ("value", c.c_double)]

    pdh = c.WinDLL("pdh")
    bindings = {
        "PdhOpenQueryW": (w.LPCWSTR, c.c_size_t, c.POINTER(w.HANDLE)),
        "PdhAddEnglishCounterW": (w.HANDLE, w.LPCWSTR, c.c_size_t, c.POINTER(w.HANDLE)),
        "PdhCollectQueryDataWithTime": (w.HANDLE, c.POINTER(c.c_int64)),
        "PdhGetRawCounterValue": (w.HANDLE, c.POINTER(w.DWORD), c.POINTER(Raw)),
        "PdhGetFormattedCounterValue": (
            w.HANDLE,
            w.DWORD,
            c.POINTER(w.DWORD),
            c.POINTER(Formatted),
        ),
        "PdhCloseQuery": (w.HANDLE,),
    }
    for name, arguments in bindings.items():
        function = getattr(pdh, name)
        function.argtypes = arguments
        function.restype = w.LONG
    query = w.HANDLE()
    result = pdh.PdhOpenQueryW(None, 0, c.byref(query))
    if result:
        yield {
            "timestamp": datetime.now(UTC).isoformat(),
            "monotonic_seconds": time.monotonic(),
            "query_status": _code(result),
            "operation": "PdhOpenQueryW",
            "counters": {},
        }
        return
    try:
        handles = {}
        for path in paths:
            handle = w.HANDLE()
            result = pdh.PdhAddEnglishCounterW(query, path, 0, c.byref(handle))
            handles[path] = (handle, result)
        index = 0
        while not count or index <= count:
            tick = time.monotonic()
            when = c.c_int64()
            collected = pdh.PdhCollectQueryDataWithTime(query, c.byref(when))
            collected_at = time.monotonic()
            timestamp = (
                local_filetime_to_utc(when.value)
                if when.value and not collected
                else datetime.now(UTC)
            )
            frame = {
                "timestamp": timestamp.isoformat(),
                "monotonic_seconds": collected_at,
                "query_timestamp_filetime": when.value or None,
                "initializing": index == 0,
                "query_status": _code(collected),
                "operation": "PdhCollectQueryDataWithTime",
                "counters": {},
            }
            for path, (handle, added) in handles.items():
                entry = {"add_status": _code(added)}
                frame["counters"][path] = entry
                if added or collected:
                    continue
                raw, formatted = Raw(), Formatted()
                raw.status = formatted.status = 0xFFFFFFFF
                raw_result = pdh.PdhGetRawCounterValue(handle, None, c.byref(raw))
                format_result = pdh.PdhGetFormattedCounterValue(
                    handle, PDH_FMT_DOUBLE, None, c.byref(formatted)
                )
                entry.update(
                    raw_value=None if raw_result else raw.first,
                    raw_second_value=None if raw_result else raw.second,
                    raw_timestamp_filetime=None
                    if raw_result
                    else (
                        (raw.timestamp.dwHighDateTime << 32)
                        | raw.timestamp.dwLowDateTime
                    ),
                    raw_status=None if raw.status == 0xFFFFFFFF else _code(raw.status),
                    raw_result=_code(raw_result),
                    # Strings preserve negative/non-finite results in valid JSON.
                    cooked_value=repr(formatted.value) if not format_result else None,
                    counter_status=None
                    if formatted.status == 0xFFFFFFFF
                    else _code(formatted.status),
                    format_result=_code(format_result),
                )
            yield frame
            index += 1
            if not count or index <= count:
                time.sleep(max(0, 1 - (time.monotonic() - tick)))
    finally:
        pdh.PdhCloseQuery(query)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=0)
    parser.add_argument("counter", nargs="+")
    args = parser.parse_args()
    for frame in windows_frames(args.counter, args.count):
        print(json.dumps(frame, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
