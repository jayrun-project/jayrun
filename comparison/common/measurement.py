"""External Linux process-tree and NVML sampling. All clocks are host monotonic."""
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid

import psutil

now = time.monotonic_ns


def pss_bytes(pid):
    try:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            for line in f:
                if line.startswith("Pss:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ProcessLookupError):
        pass
    return None


class Observer:
    def __init__(self, device, gpu_index, *, require_ac=False, systemd_scope=False, min_gpu_limit_w=None):
        self.require_ac = require_ac
        self.min_gpu_limit_w = min_gpu_limit_w
        self.supplies = []
        for online in sorted(Path("/sys/class/power_supply").glob("*/online")):
            if (online.parent / "type").read_text().strip() in {"Mains", "USB_C", "USB_PD"}:
                self.supplies.append(online)
        self.scope = None
        self.slice = None
        if systemd_scope:
            group = subprocess.check_output(
                ["systemctl", "--user", "show", "app.slice", "--property=ControlGroup", "--value"],
                text=True).strip()
            if not group.startswith("/"):
                raise RuntimeError("user systemd app.slice is unavailable")
            self.slice = Path("/sys/fs/cgroup") / group.lstrip("/")
        self.device = device
        self.known = {}
        self.gpu = None
        if device == "cuda":
            import pynvml as nv
            nv.nvmlInit()
            self.nv = nv
            self.gpu = nv.nvmlDeviceGetHandleByIndex(gpu_index)

    def ac_online(self):
        if self.supplies:
            return any(path.read_text().strip() == "1" for path in self.supplies)
        return None

    def gpu_limit_mw(self):
        if self.gpu:
            try:
                return self.nv.nvmlDeviceGetEnforcedPowerLimit(self.gpu)
            except self.nv.NVMLError_NotSupported:
                pass
        return None

    def power_ok(self, sample):
        if self.require_ac and sample["ac_online"] is not True:
            return False
        if self.min_gpu_limit_w is not None:
            limit = sample.get("gpu_limit_mw")
            return limit is not None and limit >= 1000 * self.min_gpu_limit_w
        return True

    def command(self, command):
        if self.slice is None:
            return command
        unit = f"mnist-{uuid.uuid4().hex}.scope"
        self.scope = self.slice / unit
        return ["systemd-run", "--user", "--scope", "--quiet", "--slice=app.slice",
                "--unit=" + unit, "-p", "MemoryAccounting=yes", "--", *command]

    def hardware(self):
        import platform
        cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                    if line.startswith("model name")), platform.machine())
        info = dict(platform=platform.platform(), cpu=cpu, ram_bytes=psutil.virtual_memory().total,
                    logical_cpus=psutil.cpu_count(), cpu_affinity=psutil.Process().cpu_affinity())
        for key, path in {"platform_profile": "/sys/firmware/acpi/platform_profile",
                          "cpu0_governor": "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"}.items():
            if Path(path).is_file():
                info[key] = Path(path).read_text().strip()
        info["ac_supplies"] = [p.parent.name for p in self.supplies]
        if self.gpu:
            n, g = self.nv, self.gpu
            info.update(gpu=n.nvmlDeviceGetName(g), uuid=n.nvmlDeviceGetUUID(g),
                        driver=n.nvmlSystemGetDriverVersion(), vram_bytes=n.nvmlDeviceGetMemoryInfo(g).total)
            info["enforced_limit_at_setup_mw"] = self.gpu_limit_mw()
            try:
                info["default_gpu_limit_mw"] = n.nvmlDeviceGetPowerManagementDefaultLimit(g)
            except n.NVMLError_NotSupported:
                pass
        return info

    def sample(self, root=None):
        if root is not None:
            try:
                for p in [root, *root.children(recursive=True)]:
                    self.known[p.pid] = p
            except psutil.Error:
                pass
        cgroup = {}
        if self.scope is not None and self.scope.is_dir():
            try:
                for procs in self.scope.rglob("cgroup.procs"):
                    for pid in procs.read_text().split():
                        try:
                            proc = psutil.Process(int(pid))
                            self.known[proc.pid] = proc
                        except psutil.NoSuchProcess:
                            pass
                for name in ("memory.current", "memory.peak"):
                    cgroup[name] = int((self.scope / name).read_text())
                times = dict(line.split() for line in (self.scope / "cpu.stat").read_text().splitlines())
                cgroup["cpu_usec"] = int(times["usage_usec"])
            except FileNotFoundError:
                pass  # The scope is removed after its last process exits.
        rows = []
        for pid, p in self.known.copy().items():
            try:
                if not p.is_running() or p.status() == psutil.STATUS_ZOMBIE:
                    del self.known[pid]
                    continue
                t = p.cpu_times()
                rows.append((pid, p.num_threads(), pss_bytes(pid), round(t.user + t.system, 3)))
            except (OSError, psutil.Error):
                self.known.pop(pid, None)
        data = {"ns": now(), "utc_ns": time.time_ns(), "p": rows, "ac_online": self.ac_online(), "cgroup": cgroup}
        if self.gpu:
            n, g = self.nv, self.gpu
            owners = {p.pid: p.usedGpuMemory for p in n.nvmlDeviceGetComputeRunningProcesses(g)}
            data.update(board=n.nvmlDeviceGetMemoryInfo(g).used, util=n.nvmlDeviceGetUtilizationRates(g).gpu,
                        gpu_pids=owners, temp=n.nvmlDeviceGetTemperature(g, n.NVML_TEMPERATURE_GPU),
                        mhz=n.nvmlDeviceGetClockInfo(g, n.NVML_CLOCK_SM), gpu_limit_mw=self.gpu_limit_mw())
        return data

    def close(self):
        if self.gpu:
            self.nv.nvmlShutdown()


def measure(command, env, home, observer, timeout, interval=0.15):
    log = home / "console.log"
    seen = []
    command = observer.command(command)
    before = observer.sample()
    if not observer.power_ok(before):
        raise RuntimeError("requested power conditions are unavailable before launch")
    with log.open("wb") as console:
        launch = now()
        child = subprocess.Popen(command, env=env, cwd=home, stdout=console, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        root = psutil.Process(child.pid)
        deadline = time.monotonic() + timeout
        timed_out = False
        try:
            while child.poll() is None:
                seen.append(observer.sample(root))
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                try:
                    child.wait(timeout=min(remaining, interval))
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
    exited = now()
    time.sleep(.5)
    after = observer.sample()
    # A failed or leaking cell must not leave its own services in the next cell.
    for p in list(observer.known.values()):
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(list(observer.known.values()), timeout=4)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(alive, timeout=3)
    samples = [before, *seen, after]
    pids = {process[0] for sample in seen for process in sample["p"]}
    return dict(launch_ns=launch, exited_ns=exited, before=before, after=after, observations=seen,
                returncode=child.returncode, timed_out=timed_out,
                power_verified=all(observer.power_ok(sample) for sample in samples),
                scope_observed=any("memory.peak" in sample["cgroup"] for sample in seen),
                residual_processes=bool(after["p"]) or bool(pids.intersection(after.get("gpu_pids", {}))))
