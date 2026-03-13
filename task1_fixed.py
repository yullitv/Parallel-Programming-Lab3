import threading
import random
import time

NUM_ACCOUNTS = 150
NUM_THREADS  = 1000
DURATION     = 3   # секунди


class BankAccount:
    def __init__(self, account_id, balance):
        self.account_id = account_id
        self.balance    = balance
        self.lock       = threading.Lock()


class BankSafe:
    def __init__(self, n):
        self.accounts = [BankAccount(i, random.randint(100, 1000))
                         for i in range(n)]
        self.initial        = sum(a.balance for a in self.accounts)
        self.ok_count       = 0
        self.fail_count     = 0
        self._stats_lock    = threading.Lock()

    def transfer(self, src_id, dst_id, amount):
        src = self.accounts[src_id]
        dst = self.accounts[dst_id]

        # LOCK ORDERING: завжди беремо замок з меншим id першим
        first, second = (src, dst) if src.account_id < dst.account_id \
                                   else (dst, src)
        with first.lock:
            with second.lock:
                # Атомарна операція — Race Condition неможлива
                if src.balance >= amount:
                    src.balance -= amount
                    dst.balance += amount
                    with self._stats_lock:
                        self.ok_count += 1
                else:
                    with self._stats_lock:
                        self.fail_count += 1

    def total(self):
        for acc in sorted(self.accounts, key=lambda a: a.account_id):
            acc.lock.acquire()
        total = sum(a.balance for a in self.accounts)
        for acc in self.accounts:
            acc.lock.release()
        return total


def run_safe_bank():
    print("=" * 60)
    print("БАНК З РІШЕННЯМ (Lock Ordering + Per-Account Lock)")
    print("=" * 60)

    bank = BankSafe(NUM_ACCOUNTS)
    print(f"Рахунків: {NUM_ACCOUNTS}  |  Потоків: {NUM_THREADS}  |  Тривалість: {DURATION}с")
    print(f"Початкова сума: {bank.initial}")

    stop = threading.Event()
    t0 = time.perf_counter()

    def worker():
        while not stop.is_set():
            a, b = random.sample(range(NUM_ACCOUNTS), 2)
            bank.transfer(a, b, random.randint(1, 50))

    threads = [threading.Thread(target=worker, daemon=True)
               for _ in range(NUM_THREADS)]
    for t in threads:
        t.start()

    time.sleep(DURATION)
    stop.set()
    for t in threads:
        t.join()

    elapsed = time.perf_counter() - t0
    final   = bank.total()

    print(f"\nЧас виконання:           {elapsed:.2f} с")
    print(f"Успішних переказів:      {bank.ok_count:,}")
    print(f"Відхилено (мало коштів): {bank.fail_count:,}")
    print(f"Кінцева сума:            {final}")
    if final == bank.initial:
        print(" Цілісність збережена!")
    else:
        print(f" Порушено! Різниця: {final - bank.initial:+d}")
    print()


def benchmark_threads():
    """Вплив кількості потоків на продуктивність."""
    print("=" * 60)
    print("БЕНЧМАРК: кількість потоків vs переказів/с")
    print("=" * 60)
    print(f"{'Потоків':>10} | {'Переказів/с':>14} | {'OK?':>5}")
    print("-" * 36)

    for n in [1, 10, 50, 100, 500, 1000]:
        bank = BankSafe(NUM_ACCOUNTS)
        stop = threading.Event()

        def worker():
            while not stop.is_set():
                a, b = random.sample(range(NUM_ACCOUNTS), 2)
                bank.transfer(a, b, random.randint(1, 50))

        ts = [threading.Thread(target=worker, daemon=True) for _ in range(n)]
        t0 = time.perf_counter()
        for t in ts:
            t.start()
        time.sleep(1.5)
        stop.set()
        for t in ts:
            t.join()
        elapsed = time.perf_counter() - t0

        tps = bank.ok_count / elapsed
        ok  = "OK" if bank.total() == bank.initial else "Problem"
        print(f"{n:>10} | {tps:>14,.0f} | {ok:>5}")
    print()


if __name__ == "__main__":
    run_safe_bank()
    benchmark_threads()
