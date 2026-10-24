"""HumanEval tarzı örnek dosya: arayüz demosu ve testler için.

Gerçek veri setleri hazır olana kadar (#2) bu dosya kullanılır.
"""


def is_prime(n):
    """n asal mı?"""
    if n < 2:
        return False
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return False
    return True


def primes_up_to(limit):
    return [x for x in range(limit + 1) if is_prime(x)]


def fib(n):
    # Özyinelemeli Fibonacci
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


class Stats:
    def __init__(self, values):
        self.values = list(values)

    def mean(self):
        return sum(self.values) / len(self.values) if self.values else 0.0

    def variance(self):
        m = self.mean()
        return sum((v - m) ** 2 for v in self.values) / len(self.values) if self.values else 0.0

    def summary(self):
        return {"mean": self.mean(), "variance": self.variance(), "max": max(self.values, default=None)}


def report(limit):
    primes = primes_up_to(limit)
    stats = Stats(primes)
    print(f"{len(primes)} asal, fib(10)={fib(10)}")
    return stats.summary()
