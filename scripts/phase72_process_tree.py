"""Benchmark-only Windows launcher containment and memory attribution."""

import os
import platform
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep


class AttributionError(RuntimeError):
    """The trial's launcher and interpreter were not fully accounted for."""


def current_identity(python: Path) -> dict:
    import win32api
    import win32process

    handle = win32api.GetCurrentProcess()
    image = Path(win32process.GetModuleFileNameEx(handle, 0))
    if (
        sys.prefix == sys.base_prefix
        or not Path(sys.executable).samefile(python)
        or not image.samefile(sys._base_executable)
        or image.samefile(python)
    ):
        raise AttributionError(
            "worker did not run in the expected Windows venv interpreter"
        )
    return {
        "pid": os.getpid(),
        "parent_pid": os.getppid(),
        "created_at": win32process.GetProcessTimes(handle)["CreationTime"].isoformat(),
    }


def current_peak_working_set() -> int:
    import win32api
    import win32process

    return win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())[
        "PeakWorkingSetSize"
    ]


def platform_command_audit(emit):
    """Permit and record the pinned CPython Windows version fallback only."""
    import win32api

    shell = Path(win32api.GetSystemDirectory()) / "cmd.exe"
    version_fallback = platform._syscmd_ver.__code__
    recorded = False

    def audit(event, args):
        nonlocal recorded
        if event != "subprocess.Popen":
            return
        executable, command, _, _ = args
        frame = sys._getframe(1)
        while frame is not None and frame.f_code is not version_fallback:
            frame = frame.f_back
        if (
            recorded
            or frame is None
            or not isinstance(command, str)
            or command.casefold() != f'{executable} /c "ver"'.casefold()
            or not Path(executable).samefile(shell)
        ):
            raise AttributionError("unexpected subprocess request in the memory worker")
        recorded = True
        emit("platform_version_helper")

    return audit


class WindowsWorker:
    def __init__(self, command: list[str], **kwargs):
        import psutil
        import win32api
        import win32con
        import win32job
        import win32process

        self.job_api = win32job
        self.process_api = win32process
        self.open_process = win32api.OpenProcess
        self.memory_access = (
            win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ
        )
        self.get_process = psutil.Process
        self.python = Path(command[0])
        self.platform_shell = Path(win32api.GetSystemDirectory()) / "cmd.exe"
        self.handles = {}
        self.identity = None
        self.process = None
        self.assigned = False
        self.cleanup_confirmed = False
        self.job = win32job.CreateJobObject(None, "")
        try:
            info = win32job.QueryInformationJobObject(
                self.job, win32job.JobObjectExtendedLimitInformation
            )
            info["BasicLimitInformation"]["LimitFlags"] = (
                win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            )
            win32job.SetInformationJobObject(
                self.job, win32job.JobObjectExtendedLimitInformation, info
            )
            self.process = subprocess.Popen(
                command, creationflags=win32con.CREATE_SUSPENDED, **kwargs
            )
            launcher = self.process.pid
            self.handles[launcher] = self.open_process(
                self.memory_access
                | win32con.PROCESS_SET_QUOTA
                | win32con.PROCESS_TERMINATE,
                False,
                launcher,
            )
            win32job.AssignProcessToJobObject(self.job, self.handles[launcher])
            self.assigned = True
            self.get_process(launcher).resume()
        except BaseException as error:
            try:
                self.close()
            except Exception as cleanup:
                error.add_note(f"worker cleanup unconfirmed: {type(cleanup).__name__}")
            raise

    def accounting(self) -> dict:
        api = self.job_api
        return api.QueryInformationJobObject(
            self.job, api.JobObjectBasicAccountingInformation
        )

    def members(self) -> tuple[int, ...]:
        api = self.job_api
        return tuple(
            sorted(
                api.QueryInformationJobObject(self.job, api.JobObjectBasicProcessIdList)
            )
        )

    def attribute(self, identity: dict) -> None:
        parent, pid = self.process.pid, identity["pid"]
        if (
            type(pid) is not int
            or pid <= 0
            or pid == parent
            or identity["parent_pid"] != parent
            or set(self.members()) != {parent, pid}
        ):
            raise AttributionError(
                "interpreter must be the launcher's sole owned child"
            )
        handle = self.open_process(self.memory_access, False, pid)
        self.handles[pid] = handle
        created = self.process_api.GetProcessTimes(handle)["CreationTime"].isoformat()
        if (
            created != identity["created_at"]
            or not self.job_api.IsProcessInJob(handle, self.job)
            or self.get_process(pid).ppid() != parent
            or not Path(self.get_process(parent).exe()).samefile(self.python)
            or Path(self.get_process(pid).exe()).samefile(self.python)
        ):
            raise AttributionError(
                "interpreter identity, creation time or ancestry mismatch"
            )
        self.identity = identity

    def sample(self, platform_helper_observed=lambda: False) -> dict | None:
        before = self.accounting()
        if before["TotalProcesses"] > 2 and (
            before["TotalProcesses"] > 3 or not platform_helper_observed()
        ):
            raise AttributionError("unexpected process creation in the benchmark job")
        if self.identity is None or before["ActiveProcesses"] < 2:
            return None
        members = set(self.members())
        baseline = {self.process.pid, self.identity["pid"]}
        if len(members) != before["ActiveProcesses"]:
            return None  # Membership changed between native queries.
        if not baseline <= members:
            raise AttributionError(
                "owned job is missing the attributed launcher or interpreter"
            )
        try:
            for pid in members - baseline - self.handles.keys():
                handle = self.open_process(self.memory_access, False, pid)
                self.handles[pid] = handle
                process = self.get_process(pid)
                if (
                    not self.job_api.IsProcessInJob(handle, self.job)
                    or process.ppid() != self.identity["pid"]
                    or not Path(process.exe()).samefile(self.platform_shell)
                ):
                    raise AttributionError("unrecognized Windows version helper")
            rows = {
                pid: self.process_api.GetProcessMemoryInfo(self.handles[pid])
                for pid in members
            }
        except AttributionError:
            raise
        except Exception:
            status = self.accounting()
            if status["ActiveProcesses"] < before["ActiveProcesses"]:
                return None
            raise
        after = self.accounting()
        if after["TotalProcesses"] > 2 and (
            after["TotalProcesses"] > 3 or not platform_helper_observed()
        ):
            raise AttributionError(
                "unexpected process creation during the memory sample"
            )
        if (
            after["ActiveProcesses"] != len(members)
            or after["TotalProcesses"] != before["TotalProcesses"]
        ):
            return None
        return {
            "owned_member_count": len(members),
            "tree_working_set_bytes": sum(
                row["WorkingSetSize"] for row in rows.values()
            ),
            "tree_private_commit_bytes": sum(
                row["PagefileUsage"] for row in rows.values()
            ),
            "interpreter_working_set_bytes": rows[self.identity["pid"]][
                "WorkingSetSize"
            ],
        }

    def close(self) -> None:
        deadline = monotonic() + 5
        try:
            if self.accounting()["ActiveProcesses"]:
                self.job_api.TerminateJobObject(self.job, 1)
            if self.process is not None:
                # Assignment can fail while the never-resumed launcher is still outside the job.
                if not self.assigned and self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=max(0, deadline - monotonic()))
            while self.accounting()["ActiveProcesses"]:
                if monotonic() >= deadline:
                    raise TimeoutError("worker job still owns active processes")
                sleep(min(0.02, max(0, deadline - monotonic())))
            self.cleanup_confirmed = True
        finally:
            self.job.Close()
            for handle in self.handles.values():
                handle.Close()
