"""Original AtCoder solution kernels. Scalars use bounded-width arithmetic."""

import json
from pathlib import Path

from app import Lab


# Fix the split and expected costs before evaluating. n is the collection length.
DISCOVERY = [
    ('abc102_b', 'O(n)', 'max(a) - min(a)', ([2, 8, 4],), 6),
    ('abc207_a', 'O(1)', 'x + y + z - min(x, y, z)', (2, 5, 4), 9),
    ('abc180_b', 'O(n)', '(sum(abs(x) for x in a), sum(x*x for x in a)**0.5, max(abs(x) for x in a))', ([3, -4],), (7, 5, 4)),
    ('abc156_a', 'O(1)', 'y + max(10-x, 0)*100', (8, 1200), 1400),
    ('abc187_b', 'O(n²)', 'sum(abs(y-v) <= abs(x-u) for x,y in a for u,v in a if x < u)', ([(0,0),(2,1),(3,5)],), 1),
    ('abc088_b', 'O(n log n)', 'sum(sorted(a, reverse=True)[::2]) - sum(sorted(a, reverse=True)[1::2])', ([2,7,4],), 5),
    ('abc153_b', 'O(n)', 'sum(a) >= x', ([2,4], 6), True),
    ('abc094_a', 'O(1)', 'x <= z <= x+y', (2,3,5), True),
    ('abc171_b', 'O(n log n)', 'sum(sorted(a)[:x])', ([4,2,5], 2), 6),
    ('abc124_b', 'O(n²)', 'sum(a[i] >= max(a[:i+1]) for i in range(len(a)))', ([2,1,3],), 2),
    ('abc067_b', 'O(n log n)', 'sum(sorted(a)[-x:])', ([2,5,4], 2), 9),
    ('abc181_b', 'O(n)', 'sum((r-l+1)*(r+l)//2 for l,r in a)', ([(1,2),(4,4)],), 7),
]
CONFIRMATION = [
    ('abc192_b', 'O(n)', 'all(c.isupper() if i%2 else c.islower() for i,c in enumerate(a))', ('aBc',), True),
    ('abc113_b', 'O(n)', 'min(range(len(a)), key=lambda i: abs(y-(x-a[i]*0.006)))+1', ([100,500], 20,17), 2),
    ('abc132_c', 'O(n log n)', 'sorted(a)[len(a)//2] - sorted(a)[len(a)//2-1]', ([1,2,5,7],), 3),
    ('abc186_a', 'O(1)', 'x//y', (10,3), 3),
    ('abc015_b', 'O(n)', '(sum(a)+len(a)-a.count(0)-1)//(len(a)-a.count(0))', ([0,2,5],), 4),
    ('abc213_b', 'O(n log n)', 'a.index(sorted(a)[-2])+1', ([8,1,4],), 3),
    ('abc220_a', 'O(1)', '(x+z-1)//z*z if (x+z-1)//z*z <= y else -1', (5,10,3), 6),
    ('abc103_a', 'O(1)', 'max(x,y,z)-min(x,y,z)', (1,8,2), 7),
]


FINAL = [
    ('abc101_a', 'O(1)', "a.count('+') - a.count('-')", ('++-+',), 2),
    ('abc143_a', 'O(1)', 'max(0, x-2*y)', (12,3), 6),
    ('abc163_b', 'O(n)', 'max(-1, x-sum(a))', ([2,4],8), 2),
    ('abc055_a', 'O(1)', '800*x - 200*(x//15)', (15,), 11800),
    ('abc064_b', 'O(n)', 'max(a)-min(a)', ([4,1,8],), 7),
    ('abc142_a', 'O(1)', '((x+1)//2)/x', (4,), 0.5),
]


FRESH_CHECKS = [
    ('abc095_a', 'O(1)', "700 + 100*a.count('o')", ('oxo',), 900),
    ('abc150_b', 'O(n)', "a.count('ABC')", ('ABCABC',), 2),
    ('abc272_a', 'O(n)', 'sum(a)', ([2, 7, 1],), 10),
    ('abc329_b', 'O(n log n)', 'sorted(set(a))[-2]', ([5, 2, 5, 4],), 4),
    ('abc152_a', 'O(1)', 'x == y', (3, 2), False),
    ('abc184_a', 'O(1)', 'a[0]*a[3]-a[1]*a[2]', ([1, 2, 3, 4],), -2),
]

HOLDOUT = [
    ('abc141_b', 'O(n)', "all(c != ('L' if i%2 == 0 else 'R') for i,c in enumerate(a))", ('RUDL',), True),
    ('abc324_a', 'O(n)', 'all(x == a[0] for x in a)', ([3, 3, 2],), False),
    ('abc088_a', 'O(1)', 'x % 500 <= y', (2018, 18), True),
    ('abc164_a', 'O(1)', 'x <= y', (4, 2), False),
    ('abc142_b', 'O(n)', 'sum(h >= x for h in a)', ([150, 160, 170], 160), 2),
]

# Only exact lengths specified by the problem are included in the source.
FIXED_LENGTH = {'abc101_a': 4, 'abc095_a': 3}


def main():
    lab = Lab(Path(__file__).parent / 'models')
    rows = []
    for split, cases in [('discovery', DISCOVERY), ('confirmation', CONFIRMATION), ('final', FINAL),
                         ('fresh', FRESH_CHECKS), ('holdout', HOLDOUT)]:
        for problem, expected, expression, args, answer in cases:
            names = ('a', 'x', 'y') if isinstance(args[0], (list, str)) else ('x', 'y', 'z')
            guard = f"    assert len(a) == {FIXED_LENGTH[problem]}\n" if problem in FIXED_LENGTH else ''
            source = f"def solve({', '.join(names[:len(args)])}):\n{guard}    return {expression}"
            scope = {}
            exec(source, scope)
            assert scope['solve'](*args) == answer, problem
            prediction = lab.analyze(source)
            route = prediction['contest_evidence'] or prediction['classroom'] or prediction['contest']
            rows.append(dict(problem=problem, split=split, expected=expected, predicted=route['label']))
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
