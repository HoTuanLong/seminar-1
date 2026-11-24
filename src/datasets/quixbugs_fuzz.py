import copy
import importlib.util
import json
import math
import random
import signal
import string
import sys

CALL_TIMEOUT = 2.0
MAX_COUNTEREXAMPLES = 5


def ints(r, n, lo, hi):
    return [r.randint(lo, hi) for _ in range(n)]


def word(r, alphabet, lo, hi):
    return "".join(r.choice(alphabet) for _ in range(r.randint(lo, hi)))


def sorted_ints(r):
    return sorted(ints(r, r.randint(0, 10), 0, 10))


def nested(r, depth=0):
    return [nested(r, depth + 1) if depth < 3 and r.random() < 0.3 else r.randint(0, 9)
            for _ in range(r.randint(0, 4))]


def k_sorted(r):
    k = r.randint(0, 4)
    arr = sorted(ints(r, r.randint(0, 10), 0, 20))
    blocks = [arr[i:i + k + 1] for i in range(0, len(arr), k + 1)]
    for b in blocks:
        r.shuffle(b)
    return [[x for b in blocks for x in b], k]


def palindrome(r):
    n = r.randint(1, 7)
    half = [r.randint(1, 9)] + ints(r, (n + 1) // 2 - 1, 0, 9)
    return half + half[:n // 2][::-1]


def permutation(r):
    while True:
        perm = r.sample(range(1, 10), r.randint(2, 6))
        if perm != sorted(perm, reverse=True):  # the last permutation has no successor
            return perm


def rpn(r, depth=0):
    if depth >= 3 or r.random() < 0.3:
        return [float(r.randint(1, 9))]
    return rpn(r, depth + 1) + rpn(r, depth + 1) + [r.choice("+-*/")]


def infix(r):
    tokens = []
    for i in range(r.randint(0, 5)):
        tokens += ([r.choice("+-*/")] if i else []) + [r.randint(1, 50)]
    return tokens


def wrap_args(r):
    # Words shorter than cols: the reference loops forever when a word after a space exceeds cols.
    cols = r.randint(12, 20)
    return [" ".join(word(r, string.ascii_lowercase, 1, 10) for _ in range(r.randint(0, 15))), cols]


GENERATORS = {
    "bitcount": lambda r: [r.randint(0, 2 ** 16)],
    "bucketsort": lambda r: (lambda k: [ints(r, r.randint(0, 10), 0, k - 1), k])(r.randint(1, 15)),
    "find_first_in_sorted": lambda r: [sorted_ints(r), r.randint(-1, 11)],
    "find_in_sorted": lambda r: [sorted_ints(r), r.randint(-1, 11)],
    "flatten": lambda r: [nested(r)],
    "gcd": lambda r: [r.randint(0, 1000), r.randint(0, 1000)],
    "get_factors": lambda r: [r.randint(1, 5000)],
    "hanoi": lambda r: [r.randint(0, 7)] + r.sample([1, 2, 3], 2),
    "is_valid_parenthesization": lambda r: [word(r, "()", 0, 12)],
    "kheapsort": k_sorted,
    "knapsack": lambda r: [r.randint(0, 50), [[r.randint(1, 20), r.randint(1, 50)] for _ in range(r.randint(0, 8))]],
    "kth": lambda r: (lambda a: [a, r.randint(0, len(a) - 1)])(ints(r, r.randint(1, 10), 0, 20)),
    "lcs_length": lambda r: [word(r, "abc", 0, 8), word(r, "abc", 0, 8)],
    "levenshtein": lambda r: [word(r, "abc", 0, 6), word(r, "abc", 0, 6)],
    "lis": lambda r: [r.sample(range(50), r.randint(0, 10))],
    "longest_common_subsequence": lambda r: [word(r, "abcd", 0, 8), word(r, "abcd", 0, 8)],
    "max_sublist_sum": lambda r: [ints(r, r.randint(0, 10), -10, 10)],
    "mergesort": lambda r: [ints(r, r.randint(0, 12), -20, 20)],
    "next_palindrome": lambda r: [palindrome(r)],
    "next_permutation": lambda r: [permutation(r)],
    "pascal": lambda r: [r.randint(1, 12)],
    "possible_change": lambda r: [r.sample(range(1, 30), r.randint(0, 4)), r.randint(-5, 40)],
    "powerset": lambda r: [list(string.ascii_lowercase[:r.randint(0, 5)])],
    "quicksort": lambda r: [ints(r, r.randint(0, 12), -20, 20)],
    "rpn_eval": lambda r: [rpn(r)],
    "shunting_yard": lambda r: [infix(r)],
    "sieve": lambda r: [r.randint(1, 300)],
    "sqrt": lambda r: [r.uniform(0.5, 1000.0), 0.01],
    "subsequences": lambda r: (lambda a: [a, a + r.randint(0, 6), r.randint(0, 4)])(r.randint(1, 6)),
    "to_base": lambda r: [r.randint(0, 100000), r.randint(2, 36)],
    "wrap": wrap_args,
}


def normalize(value):
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if hasattr(value, "__next__"):
        return [normalize(v) for v in value]
    return value


def equal(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


def is_subsequence(sub, seq):
    it = iter(seq)
    return all(ch in it for ch in sub)


# Programs whose correct output is not unique: compare by the specified property instead.
CHECKERS = {
    "find_in_sorted": lambda args, ref, out: out == -1 if ref == -1 else
    (isinstance(out, int) and 0 <= out < len(args[0]) and args[0][out] == args[1]),
    "longest_common_subsequence": lambda args, ref, out: isinstance(out, str) and len(out) == len(ref)
    and is_subsequence(out, args[0]) and is_subsequence(out, args[1]),
    "powerset": lambda args, ref, out: isinstance(out, list) and all(isinstance(s, list) for s in out)
    and sorted(map(sorted, out)) == sorted(map(sorted, ref)),
    "sqrt": lambda args, ref, out: isinstance(out, (int, float)) and abs(out - math.sqrt(args[0])) <= args[1],
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _alarm(signum, frame):
    raise TimeoutError("call timed out")


def call(func, args):
    signal.setitimer(signal.ITIMER_REAL, CALL_TIMEOUT)
    try:
        return "ok", normalize(func(*copy.deepcopy(args)))
    except (Exception, SystemExit) as e:
        return "error", f"{type(e).__name__}: {e}"[:200]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def main(name, cand_file, ref_file, seed, n):
    sys.setrecursionlimit(10000)
    signal.signal(signal.SIGALRM, _alarm)
    ref = getattr(load(ref_file, "reference_" + name), name)
    cand = getattr(load(cand_file, "candidate_" + name), name)
    rng = random.Random(f"{seed}-{name}")
    check = CHECKERS.get(name, lambda args, r, o: equal(r, o))
    seen, compared, skipped, counterexamples = set(), 0, 0, []
    for _ in range(n * 5):
        if compared + skipped >= n or len(counterexamples) >= MAX_COUNTEREXAMPLES:
            break
        args = GENERATORS[name](rng)
        key = json.dumps(args)
        if key in seen:
            continue
        seen.add(key)
        ref_kind, expected = call(ref, args)
        if ref_kind != "ok":
            skipped += 1
            continue
        compared += 1
        kind, actual = call(cand, args)
        if kind != "ok" or not check(args, expected, actual):
            counterexamples.append({"input": args, "expected": expected, "actual": actual, "kind": kind})
    print(json.dumps({"compared": compared, "skipped": skipped, "counterexamples": counterexamples}, default=repr))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
