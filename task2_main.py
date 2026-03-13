import os
import sys
import time
import random
import struct
import socket
import subprocess
import mmap
import statistics
from pathlib import Path

SCRIPT_DIR    = Path(__file__).parent
WORKER_PIPE   = str(SCRIPT_DIR / "worker_pipe.exe")
WORKER_SHM    = str(SCRIPT_DIR / "worker_shm.exe")
WORKER_SOCKET = str(SCRIPT_DIR / "worker_socket.exe")

# Якщо компілятор не додає .exe (деякі MinGW конфіги)
for attr, path in [("WORKER_PIPE", WORKER_PIPE),
                   ("WORKER_SHM",  WORKER_SHM),
                   ("WORKER_SOCKET", WORKER_SOCKET)]:
    if not Path(path).exists():
        no_ext = str(SCRIPT_DIR / Path(path).stem)
        if Path(no_ext).exists():
            globals()[attr] = no_ext

N_DEMO  = 10
N_BENCH = 100

# ──────────────────────────────────────────────────────────
# Метод 1: Windows Named Pipe
# Python створює два іменованих канали через WinAPI (ctypes),
# C++ підключається до них як клієнт.
# ──────────────────────────────────────────────────────────

import ctypes
import ctypes.wintypes as wt

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PIPE_ACCESS_INBOUND   = 0x00000001
PIPE_ACCESS_OUTBOUND  = 0x00000002
PIPE_TYPE_BYTE        = 0x00000000
PIPE_WAIT             = 0x00000000
INVALID_HANDLE_VALUE  = ctypes.c_void_p(-1).value
GENERIC_READ          = 0x80000000
GENERIC_WRITE         = 0x40000000
OPEN_EXISTING         = 3

PIPE_PY2CPP = r"\\.\pipe\lab3_py2cpp"
PIPE_CPP2PY = r"\\.\pipe\lab3_cpp2py"


def _create_named_pipe(name, access):
    h = kernel32.CreateNamedPipeA(
        name.encode(),
        access,
        PIPE_TYPE_BYTE | PIPE_WAIT,
        1,       # max instances
        4096, 4096,
        0, None
    )
    if h == INVALID_HANDLE_VALUE:
        raise OSError(f"CreateNamedPipe failed: {ctypes.get_last_error()}")
    return h


def _write_pipe(h, data: bytes):
    written = wt.DWORD(0)
    kernel32.WriteFile(h, data, len(data), ctypes.byref(written), None)


def _read_pipe(h, n: int) -> bytes:
    buf  = ctypes.create_string_buffer(n)
    read = wt.DWORD(0)
    kernel32.ReadFile(h, buf, n, ctypes.byref(read), None)
    return buf.raw[:read.value]


def demo_named_pipe(n=N_DEMO):
    # Створюємо обидва кінці до запуску воркера
    h_py2cpp = _create_named_pipe(PIPE_PY2CPP, PIPE_ACCESS_OUTBOUND)
    h_cpp2py = _create_named_pipe(PIPE_CPP2PY, PIPE_ACCESS_INBOUND)

    proc = subprocess.Popen([WORKER_PIPE], stderr=sys.stderr)

    # ConnectNamedPipe — чекаємо підключення C++
    kernel32.ConnectNamedPipe(h_py2cpp, None)
    kernel32.ConnectNamedPipe(h_cpp2py, None)

    latencies = []
    for _ in range(n):
        value = random.uniform(1.0, 1000.0)
        t0 = time.perf_counter()
        _write_pipe(h_py2cpp, struct.pack("d", value))
        raw = _read_pipe(h_cpp2py, 8)
        rtt = (time.perf_counter() - t0) * 1e6

        result = struct.unpack("d", raw)[0]
        ok = abs(result - value * 2) < 1e-9
        print(f"  надіслано={value:.4f}  отримано={result:.4f}  "
              f"RTT={rtt:.1f} мкс  {'OK' if ok else 'ПОМИЛКА'}")
        latencies.append(rtt)

    kernel32.CloseHandle(h_py2cpp)
    kernel32.CloseHandle(h_cpp2py)
    proc.wait()
    _print_stats(latencies)
    return latencies


# ──────────────────────────────────────────────────────────
# Метод 2: Windows Shared Memory (mmap)
# Python створює іменований файловий маппінг через mmap,
# C++ відкриває його через OpenFileMapping.
#
# Структура 32 байти:
#   [0..7]  double  вхід
#   [8..15] double  вихід
#   [16]    byte    ready_flag
#   [17]    byte    done_flag
#   [18]    byte    stop_flag
# ──────────────────────────────────────────────────────────

def demo_shared_memory(n=N_DEMO):
    # mmap з tagname — це і є Windows named file mapping ("lab3_shm")
    mem = mmap.mmap(-1, 32, tagname="lab3_shm")
    mem.write(b'\x00' * 32)

    proc = subprocess.Popen([WORKER_SHM], stderr=sys.stderr)
    time.sleep(0.3)   # C++ відкриває mapping

    latencies = []
    for _ in range(n):
        value = random.uniform(1.0, 1000.0)

        mem.seek(0);  mem.write(struct.pack("d", value))
        mem.seek(8);  mem.write(b'\x00' * 8)
        mem.seek(17); mem.write(b'\x00')               # done_flag = 0

        t0 = time.perf_counter()
        mem.seek(16); mem.write(b'\x01')               # ready_flag = 1

        while True:                                     # spin-wait
            mem.seek(17)
            if mem.read(1) == b'\x01': break
            time.sleep(0.000005)

        rtt = (time.perf_counter() - t0) * 1e6
        mem.seek(8)
        result = struct.unpack("d", mem.read(8))[0]

        ok = abs(result - value * 2) < 1e-9
        print(f"  надіслано={value:.4f}  отримано={result:.4f}  "
              f"RTT={rtt:.1f} мкс  {'OK' if ok else 'ПОМИЛКА'}")
        latencies.append(rtt)

    mem.seek(18); mem.write(b'\x01')    # stop_flag
    proc.wait()
    mem.close()
    _print_stats(latencies)
    return latencies


# ──────────────────────────────────────────────────────────
# Метод 3: TCP Socket (localhost:19876)
# Ідентичний Linux-версії — socket API однаковий на обох ОС
# ──────────────────────────────────────────────────────────

def demo_tcp_socket(n=N_DEMO):
    PORT = 19876
    proc = subprocess.Popen([WORKER_SOCKET], stderr=sys.stderr)
    time.sleep(0.5)   # Winsock bind + listen (трохи повільніший старт)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("127.0.0.1", PORT))

    latencies = []
    for _ in range(n):
        value = random.uniform(1.0, 1000.0)

        t0 = time.perf_counter()
        sock.sendall(struct.pack("d", value))
        raw = b""
        while len(raw) < 8:
            raw += sock.recv(8 - len(raw))
        rtt = (time.perf_counter() - t0) * 1e6

        result = struct.unpack("d", raw)[0]
        ok = abs(result - value * 2) < 1e-9
        print(f"  надіслано={value:.4f}  отримано={result:.4f}  "
              f"RTT={rtt:.1f} мкс  {'OK' if ok else 'ПОМИЛКА'}")
        latencies.append(rtt)

    sock.close()
    proc.wait()
    _print_stats(latencies)
    return latencies


# ──────────────────────────────────────────────────────────
# Бенчмарк
# ──────────────────────────────────────────────────────────

def benchmark(n=N_BENCH):
    print(f"\n{'='*62}")
    print(f"БЕНЧМАРК: {n} ітерацій на метод")
    print(f"{'='*62}\n")

    # Named Pipe
    h_out = _create_named_pipe(PIPE_PY2CPP, PIPE_ACCESS_OUTBOUND)
    h_in  = _create_named_pipe(PIPE_CPP2PY, PIPE_ACCESS_INBOUND)
    proc  = subprocess.Popen([WORKER_PIPE], stderr=subprocess.DEVNULL)
    kernel32.ConnectNamedPipe(h_out, None)
    kernel32.ConnectNamedPipe(h_in,  None)
    lats_pipe = []
    for _ in range(n):
        v = random.uniform(1, 1000)
        t0 = time.perf_counter()
        _write_pipe(h_out, struct.pack("d", v))
        _read_pipe(h_in, 8)
        lats_pipe.append((time.perf_counter() - t0) * 1e6)
    kernel32.CloseHandle(h_out)
    kernel32.CloseHandle(h_in)
    proc.wait()

    # Shared Memory
    mem2 = mmap.mmap(-1, 32, tagname="lab3_shm")
    mem2.write(b'\x00' * 32)
    proc2 = subprocess.Popen([WORKER_SHM], stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    lats_shm = []
    for _ in range(n):
        v = random.uniform(1, 1000)
        mem2.seek(0);  mem2.write(struct.pack("d", v))
        mem2.seek(17); mem2.write(b'\x00')
        t0 = time.perf_counter()
        mem2.seek(16); mem2.write(b'\x01')
        while True:
            mem2.seek(17)
            if mem2.read(1) == b'\x01': break
            time.sleep(0.000005)
        lats_shm.append((time.perf_counter() - t0) * 1e6)
    mem2.seek(18); mem2.write(b'\x01')
    proc2.wait(); mem2.close()

    # TCP Socket
    proc3 = subprocess.Popen([WORKER_SOCKET], stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("127.0.0.1", 19876))
    lats_sock = []
    for _ in range(n):
        v = random.uniform(1, 1000)
        t0 = time.perf_counter()
        sock.sendall(struct.pack("d", v))
        raw = b""
        while len(raw) < 8: raw += sock.recv(8 - len(raw))
        lats_sock.append((time.perf_counter() - t0) * 1e6)
    sock.close(); proc3.wait()

    print(f"  {'Метод (Python<->C++)':<24} | {'Min':>8} | {'Median':>9} | {'Mean':>9} | {'Max':>9}  (мкс)")
    print("  " + "-" * 68)
    for name, lats in [("Named Pipe (Win32)",  lats_pipe),
                        ("Shared Memory",       lats_shm),
                        ("TCP Socket",          lats_sock)]:
        print(f"  {name:<24} | {min(lats):>8.1f} | "
              f"{statistics.median(lats):>9.1f} | "
              f"{statistics.mean(lats):>9.1f} | "
              f"{max(lats):>9.1f}")
    print()


def _print_stats(lats):
    print(f"  -> Min={min(lats):.1f}  Median={statistics.median(lats):.1f}  "
          f"Mean={statistics.mean(lats):.1f}  Max={max(lats):.1f}  мкс\n")


# ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  ЗАДАЧА 2: Python <-> C++  |  три методи IPC (Windows)")
    print("=" * 60 + "\n")

    print("-" * 60)
    print("МЕТОД 1: Named Pipe (Win32 Named Pipes)")
    print("-" * 60)
    demo_named_pipe()

    print("-" * 60)
    print("МЕТОД 2: Shared Memory (Windows File Mapping)")
    print("-" * 60)
    demo_shared_memory()

    print("-" * 60)
    print("МЕТОД 3: TCP Socket (localhost:19876)")
    print("-" * 60)
    demo_tcp_socket()

    benchmark()
