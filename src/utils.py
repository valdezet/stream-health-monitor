import math
import os
import signal
import subprocess
import time


def now_ts():
    return time.time()


def iso_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dbfs_from_rms(rms: float, eps: float = 1e-12) -> float:
    return 20.0 * math.log10(max(rms, eps))


def safe_popen(cmd, **kwargs):
    if os.name == "nt":
        return subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, **kwargs)
    return subprocess.Popen(cmd, preexec_fn=os.setsid, **kwargs)


def terminate_process(proc) -> None:
    if not proc:
        return
    try:
        if proc.poll() is None:
            if os.name == "nt":
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        pass