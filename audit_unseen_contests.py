"""Audit original solution snippets for external AtCoder problem IDs."""

import json
from pathlib import Path

from app import Lab

CASES = [
    ('abc137_d', 'O(n log n)', 'N jobs and M days, N and M scale together', 13, '''import heapq
from collections import defaultdict
def reward(jobs, days):
    available = defaultdict(list)
    for day, pay in jobs:
        available[day].append(pay)
    heap = []
    total = 0
    for day in range(1, days+1):
        for pay in available[day]:
            heapq.heappush(heap, -pay)
        if heap:
            total -= heapq.heappop(heap)
    return total''', ('reward', ([(2, 21), (1, 20), (2, 10)], 2), 41)),
    ('abc213_c', 'O(n log n)', 'Sorting up to N distinct row and column coordinates', 0, '''def compress(cards):
    rows, cols = zip(*cards)
    rid = {v:i for i,v in enumerate(sorted(set(rows)), 1)}
    cid = {v:i for i,v in enumerate(sorted(set(cols)), 1)}
    return [(rid[r],cid[c]) for r,c in cards]''', ('compress', ([(4, 9), (2, 9), (4, 3)],), [(2, 2), (1, 2), (2, 1)])),
    ('abc231_c', 'O(n log n)', 'Sorting N heights and Q searches, N and Q scale together', 0, '''from bisect import bisect_left
def counting(heights, queries):
    heights = sorted(heights)
    size = len(heights)
    return [size-bisect_left(heights,x) for x in queries]''', ('counting', ([3, 1, 3], [1, 3, 4]), [3, 2, 0])),
    ('abc166_c', 'O(n)', 'n denotes the combined number of vertices and edges', 0, '''def peaks(heights, paths):
    good = [True]*len(heights)
    for a,b in paths:
        a -= 1
        b -= 1
        if heights[a] <= heights[b]:
            good[a] = False
        if heights[b] <= heights[a]:
            good[b] = False
    return sum(good)''', ('peaks', ([1, 3, 2], [(1, 2), (2, 3)]), 1)),
    ('abc081_b', 'O(n)', 'Values have the problem’s bounded integer width', 0, '''def shifts(values):
    return min((x & -x).bit_length()-1 for x in values)''', ('shifts', ([8, 12, 40],), 2)),
    ('abc193_b', 'O(n)', 'One scan across N shops', 0, '''def cheapest(shops):
    best = None
    for arrival, price, stock in shops:
        if stock > arrival and (best is None or price < best):
            best = price
    return -1 if best is None else best''', ('cheapest', ([(3, 9, 5), (4, 2, 4)],), 9)),
]

FRESH = [
    ('arc084_a', 'O(n log n)', 'Three arrays of length n', 0, '''from bisect import bisect_left, bisect_right
def triples(a, b, c):
    left = sorted(a)
    right = sorted(c)
    size = len(right)
    return sum(bisect_left(left, v)*(size-bisect_right(right,v)) for v in b)''',
     ('triples', ([1, 5], [2, 4], [3, 6]), 3)),
    ('abc154_c', 'O(n)', 'Average constant-time hashing', 0, '''def distinct(values):
    return len(set(values)) == len(values)''', ('distinct', ([4, 2, 4],), False)),
    ('abc140_c', 'O(n)', 'One scan of the adjacent bounds', 0, '''def upper_sum(bounds):
    return bounds[0] + bounds[-1] + sum(min(a,b) for a,b in zip(bounds,bounds[1:]))''',
     ('upper_sum', ([2, 5, 3],), 10)),
    ('abc212_c', 'O(n log n)', 'Both input lengths scale together', 0, '''from bisect import bisect_left
def closest(a, b):
    ordered = sorted(b)
    best = float('inf')
    for value in a:
        i = bisect_left(ordered, value)
        if i < len(ordered):
            best = min(best, ordered[i]-value)
        if i:
            best = min(best, value-ordered[i-1])
    return best''', ('closest', ([1, 8], [3, 9]), 1)),
]


NEXT = [
    ('abc085_b', 'O(n)', 'One hash insertion per diameter under ordinary hashing', 0, '''def layers(diameters):
    return len(set(diameters))''', ('layers', ([10, 8, 8, 6],), 3)),
    ('abc205_c', 'O(1)', 'Bounded integer arithmetic', 0, '''def compare(a, b, power):
    if power % 2 == 0:
        a, b = abs(a), abs(b)
    return '<' if a < b else '>' if a > b else "="''', ('compare', (-3, 2, 2), '>')),
    ('abc248_d', 'O(n log n)', 'Input and query counts scale together', 0, '''from bisect import bisect_left, bisect_right
from collections import defaultdict
def frequency(values, queries):
    positions = defaultdict(list)
    for index, item in enumerate(values, 1):
        positions[item].append(index)
    return [bisect_right(positions[x],r)-bisect_left(positions[x],l) for l,r,x in queries]''',
     ('frequency', ([1,2,1,3], [(1,3,1),(2,4,1)]), [2,1])),
]


INDEX_CHECKS = [
    ('abc138_e', 'O(n log n)', 'Source and target lengths scale together', 0, '''from bisect import bisect_right as search
from collections import defaultdict as buckets
def consumed(source, target):
    locations = buckets(list)
    for idx, letter in enumerate(source):
        locations[letter].append(idx)
    rounds = 0
    cursor = -1
    for letter in target:
        if letter not in locations:
            return -1
        candidate = search(locations[letter], cursor)
        if candidate == len(locations[letter]):
            candidate = 0
            rounds += 1
        cursor = locations[letter][candidate]
    return rounds*len(source)+cursor+1''', ('consumed', ('abc', 'cabca'), 7)),
    ('abc258_c', 'O(n)', 'n is string length plus number of queries', 0, '''def rotation(text, queries):
    shift = 0
    answer = []
    for kind, x in queries:
        if kind == 1:
            shift = (shift+x) % len(text)
        else:
            answer.append(text[(x-1-shift) % len(text)])
    return answer''', ('rotation', ('abc', [(1,1),(2,1),(2,3)]), ['c','b'])),
    ('abc241_d', 'O(n²)', 'List insertion can shift O(n) elements per operation', 0, '''from bisect import bisect_left, bisect_right, insort
def process(queries):
    ordered = []
    answers = []
    for kind, x, k in queries:
        if kind == 1:
            insort(ordered, x)
        else:
            i = bisect_right(ordered,x)-k if kind == 2 else bisect_left(ordered,x)+k-1
            answers.append(ordered[i] if 0 <= i < len(ordered) else -1)
    return answers''', ('process', ([(1,2,0),(1,4,0),(2,4,2),(3,3,1)],), [2,4])),
]


INSERTION_CHECKS = [
    ('abc217_d', 'O(n²)', 'Adversarial cuts repeatedly shift existing positions', 0, '''import bisect as ordered
def pieces(length, queries):
    cuts = [0, length]
    answers = []
    for kind, position in queries:
        if kind == 1:
            ordered.insort_left(cuts, position)
        else:
            i = ordered.bisect_right(cuts, position)
            answers.append(cuts[i] - cuts[i-1])
    return answers''', ('pieces', (10, [(1,4),(2,3),(2,7)]), [4,6])),
    ('abc308_c', 'O(n log n)', 'One comparison-based sort on n rows', 0, '''from fractions import Fraction
def standings(rows):
    order = list(range(len(rows)))
    order.sort(key=lambda i: -Fraction(rows[i][0], sum(rows[i])))
    return [i+1 for i in order]''', ('standings', ([(1,1),(3,1),(2,2)],), [2,1,3])),
]


def main():
    folder = Path(__file__).parent / 'models'
    lab = Lab(folder)
    results = []
    for problem, expected, assumptions, _, source, (function, args, answer) in CASES + FRESH + NEXT + INDEX_CHECKS + INSERTION_CHECKS:
        scope = {}
        exec(compile(source, problem, 'exec'), scope)
        assert scope[function](*args) == answer
        result = lab.analyze(source)
        route = result['contest_evidence'] or result['classroom'] or result['contest']
        old_route = result['classroom'] or result['contest']
        contest_id = 'abc077' if problem == 'arc084_a' else problem.split('_')[0]
        # These two estimates already had static corrections in the prior release.
        baseline = {'abc231_c': 'O(n log n)', 'abc081_b': 'O(n)', 'arc084_a': 'O(n log n)',
                    'abc212_c': 'O(n log n)', 'abc154_c': 'O(n)', 'abc085_b': 'O(n)',
                    'abc248_d': 'O(n log n)', 'abc138_e': 'O(n log n)'}.get(problem, old_route['label'])
        results.append(dict(problem=problem, expected=expected, assumptions=assumptions, before=baseline,
                            after=route['label'], contest_before=result['contest']['label'],
                            contest_after=result['contest']['label'], classroom=result['classroom'] is not None,
                            fresh=any(case[0] == problem for case in INSERTION_CHECKS),
                            source_url=f'https://atcoder.jp/contests/{contest_id}/tasks/{problem}?lang=en'))
    (folder / 'unseen_contests.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')
    for row in results:
        print(row)


if __name__ == '__main__':
    main()
