"""Observe device-wide VRAM and this process's peak resident memory during the trial."""
import os
import shutil
import subprocess
import threading


class ResourceSamples:
    def __init__(self):
        self.samples = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)
        self.thread.start()

    def _sample(self):
        smi = shutil.which("nvidia-smi")
        if smi is None:
            return
        while not self.done.is_set():
            try:
                reading = subprocess.run([smi, "--id=0", "--query-gpu=memory.used",
                                          "--format=csv,noheader,nounits"], capture_output=True,
                                         text=True, timeout=3,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if reading.returncode == 0:
                    self.samples.append(int(reading.stdout.strip()))
            except (OSError, ValueError, subprocess.TimeoutExpired):
                break
            self.done.wait(0.5)

    def finish(self):
        self.done.set()
        self.thread.join(4)
        peak_rss = None
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            # PROCESS_MEMORY_COUNTERS begins with two DWORDs followed by eight SIZE_Ts.
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                            ("peak_working_set", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            get_process = ctypes.windll.kernel32.GetCurrentProcess
            get_process.restype = wintypes.HANDLE
            get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
            get_memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
            if get_memory(get_process(), ctypes.byref(counters), counters.cb):
                peak_rss = counters.peak_working_set
        return {"gpu_ordinal":0, "device_wide_vram_samples":len(self.samples),
                "device_wide_vram_peak_MiB":max(self.samples, default=None),
                "process_peak_working_set_bytes":peak_rss}
