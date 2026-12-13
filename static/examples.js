'use strict';

const EXAMPLES = [
  { id: 'membership', name: 'Repeated membership', file: 'membership.py', group: 'Collections', cost: 'O(q · m)',
    note: 'Each of q queries can scan all m allowed values. With both lengths proportional to n, the worst case is quadratic.',
    code: `def count_matches(queries, allowed: list):
    """Count queries present in the allowed values."""
    matches = 0
    for value in queries:
        if value in allowed:
            matches += 1
    return matches` },
  { id: 'index', name: 'Direct indexing', file: 'direct_index.py', group: 'Collections', cost: 'O(1)',
    note: 'One index lookup in a built-in list, assuming a valid index.',
    code: `def first_value(values: list):
    return values[0]` },
  { id: 'halve', name: 'Repeated halving', file: 'halve.py', group: 'Control flow', cost: 'O(log n)',
    note: 'For positive integer n, halving n reaches 1 after logarithmically many iterations under unit-cost arithmetic.',
    code: `def halvings(n: int):
    steps = 0
    while n > 1:
        n //= 2
        steps += 1
    return steps` },
  { id: 'linear', name: 'Sum of squares', file: 'squares.py', group: 'Control flow', cost: 'O(n)',
    note: 'One pass over n values with a fixed amount of work per value under the unit-cost model.',
    code: `def sum_squares(values: list):
    total = 0
    for value in values:
        total += value * value
    return total` },
  { id: 'sort', name: 'Sort and traverse', file: 'sort_and_scan.py', group: 'Collections', cost: 'O(n log n)',
    note: 'Sorting n values dominates the linear traversal in the worst case, assuming constant-cost comparisons.',
    code: `def count_increases(values: list):
    ordered = sorted(values)
    increases = 0
    for index in range(1, len(ordered)):
        if ordered[index - 1] < ordered[index]:
            increases += 1
    return increases` },
  { id: 'pairs', name: 'Nested pair search', file: 'nested_pairs.py', group: 'Control flow', cost: 'O(n²)',
    note: 'The inner loop can visit n values for each of n outer iterations.',
    code: `def count_pairs(values: list, target: int):
    pairs = 0
    for left in values:
        for right in values:
            if left + right == target:
                pairs += 1
    return pairs` },
  { id: 'fixed', name: 'Fixed inner bound', file: 'fixed_inner.py', group: 'Control flow', cost: 'O(n)',
    note: 'Each of n outer iterations runs at most eight inner iterations.',
    code: `def count_bits(values: list):
    total = 0
    for value in values:
        for bit in range(8):
            total += (value >> bit) & 1
    return total` },
  { id: 'cubic', name: 'Triple search', file: 'triple_search.py', group: 'Control flow', cost: 'O(n³)',
    note: 'Three loops with n iterations each, assuming constant-cost arithmetic and comparisons.',
    code: `def count_triples(values: list, target: int):
    triples = 0
    for a in values:
        for b in values:
            for c in values:
                if a + b + c == target:
                    triples += 1
    return triples` },
  { id: 'fibonacci', name: 'Recursive Fibonacci', file: 'fibonacci.py', group: 'Recursion', cost: 'Exponential',
    note: 'Naive recursion repeats states. This theoretical growth is separate from the benchmark’s NP-hard* category.',
    code: `def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)` },
  { id: 'prefix', name: 'Repeated range sums', file: 'range_sums.py', group: 'Collections', cost: 'O(q · m)',
    note: 'Each of q queries can copy and sum a slice of m elements.',
    code: `def range_sums(values: list, queries: list):
    answers = []
    for left, right in queries:
        answers.append(sum(values[left:right]))
    return answers` },
  { id: 'queue', name: 'List as a FIFO queue', file: 'list_queue.py', group: 'Collections', cost: 'O(n²)',
    note: 'Removing the first item of a list shifts all remaining items.',
    code: `def drain(values: list):
    queue = list(values)
    total = 0
    while queue:
        total += queue.pop(0)
    return total` },
];
