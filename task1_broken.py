import threading
import random
import time

NUM_ACCOUNTS = 150
NUM_THREADS  = 1000
DURATION     = 3   # секунди


# ──────────────────────────────────────────────────────────
# RACE CONDITION: немає синхронізації взагалі
# ──────────────────────────────────────────────────────────

class BankRaceCondition:
    def __init__(self, n):
        self.accounts = [{'id': i, 'balance': random.randint(100, 1000)}
                         for i in range(n)]
        self.initial = sum(a['balance'] for a in self.accounts)

    def transfer(self, src_id, dst_id, amount):
        src = self.accounts[src_id]
        dst = self.accounts[dst_id]
        # RACE CONDITION:
        #   крок 1 — читаємо src['balance']
        #   крок 2 — yield: інший потік теж може пройти перевірку!
        #   крок 3 — обидва потоки зменшують src['balance'] → гроші зникають
        if src['balance'] >= amount:
            time.sleep(0)            # yield між перевіркою і записом
            src['balance'] -= amount
            dst['balance'] += amount

    def total(self):
        return sum(a['balance'] for a in self.accounts)


def demo_race_condition():
    print("=" * 60)
    print("RACE CONDITION — без синхронізації")
    print("=" * 60)

    bank = BankRaceCondition(NUM_ACCOUNTS)
    print(f"Рахунків: {NUM_ACCOUNTS}  |  Потоків: {NUM_THREADS}  |  Тривалість: {DURATION}с")
    print(f"Початкова сума: {bank.initial}")

    stop = threading.Event()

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

    final = bank.total()
    delta = final - bank.initial
    print(f"Кінцева сума:   {final}")
    print(f"Різниця:        {delta:+d}")
    if delta != 0:
        print(" RACE CONDITION виявлена — баланс порушено!")
    else:
        print("(Перегін не проявився цього разу, спробуйте ще раз)")
    print()


# ──────────────────────────────────────────────────────────
# DEADLOCK: замки є, але захоплюються у довільному порядку
# ──────────────────────────────────────────────────────────

class BankDeadlock:
    def __init__(self, n):
        self.accounts = [{'id': i,
                          'balance': random.randint(100, 1000),
                          'lock': threading.Lock()}
                         for i in range(n)]

    def transfer(self, src_id, dst_id, amount):
        src = self.accounts[src_id]
        dst = self.accounts[dst_id]
        # DEADLOCK:
        #   потік A: lock(src=0) → yield → чекає lock(dst=1)
        #   потік B: lock(src=1) → yield → чекає lock(dst=0)
        #   → циклічне очікування → обидва зависають назавжди
        with src['lock']:
            time.sleep(0)          # yield — підвищуємо шанс дедлоку
            with dst['lock']:
                if src['balance'] >= amount:
                    src['balance'] -= amount
                    dst['balance'] += amount


def demo_deadlock():
    print("=" * 60)
    print("DEADLOCK — неправильний порядок захоплення замків")
    print("=" * 60)

    N = 20   # менше рахунків → більше колізій → дедлок швидше
    bank = BankDeadlock(N)
    print(f"Рахунків: {N}  |  Потоків: 50")
    print("Запускаємо... (програма повинна зависнути)")

    stop = threading.Event()
    count = [0]

    def worker():
        while not stop.is_set():
            a, b = random.sample(range(N), 2)
            bank.transfer(a, b, random.randint(1, 50))
            count[0] += 1

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(50)]
    for t in threads:
        t.start()

    # Детектуємо дедлок: прогрес зупинився
    prev = 0
    for i in range(6):
        time.sleep(0.5)
        cur = count[0]
        if i >= 2 and cur == prev:
            print(f" DEADLOCK виявлено! Зроблено {cur} переказів, прогрес зупинився.")
            return      # потоки зависли — не джойнимо
        prev = cur

    stop.set()
    for t in threads:
        t.join(timeout=0.2)
    print(f"(Дедлок не проявився, переказів: {count[0]})")
    print()


if __name__ == "__main__":
    demo_race_condition()
    demo_deadlock()
