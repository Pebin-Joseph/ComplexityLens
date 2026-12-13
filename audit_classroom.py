"""Reproduce the classroom audit and the effect of routing on the contest test split."""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from app import Lab
from classroom import ClassroomModel
from contest_model import ContestModel
from contest_cost import cost_evidence
from heads import CLASSES, LABELS, MODES, model_inputs, score
from structure import extract
from train_classroom import curriculum

PROBES = [
    ('middle element', 'O(1)', 'def middle(xs):\n    return xs[len(xs) // 2]'),
    ('coordinate change', 'O(1)', 'def translate(x, y):\n    return x + 4, y - 9'),
    ('number of base-seven digits', 'O(log n)', 'def width(n):\n    digits = 1\n    while n >= 7:\n        n //= 7\n        digits += 1\n    return digits'),
    ('geometric growth', 'O(log n)', 'def ceiling_power(k):\n    power = 1\n    while power < k:\n        power *= 2\n    return power'),
    ('successive scans', 'O(n)', 'def normalize(a):\n    s = 0\n    for x in a:\n        s += x\n    for x in a:\n        s -= x // 2\n    return s'),
    ('count truthy values', 'O(n)', 'def count(xs):\n    return sum(1 for v in xs if v)'),
    ('fixed sample per row', 'O(n)', 'def tally(rows):\n    acc = 0\n    for row in rows:\n        for i in range(3):\n            acc += row[i]\n    return acc'),
    ('sort reversed', 'O(n log n)', 'def descending(a):\n    return sorted(a, reverse=True)'),
    ('sort then index', 'O(n log n)', 'def quartiles(a):\n    b = sorted(a)\n    return b[len(b)//4], b[3*len(b)//4]'),
    ('triangular loop', 'O(n²)', 'def triangle(n):\n    s = 0\n    for i in range(n):\n        for j in range(i):\n            s += i*j\n    return s'),
    ('pair differences', 'O(n²)', 'def max_difference(a):\n    best = 0\n    for x in a:\n        for y in a:\n            best = max(best, x-y)\n    return best'),
    ('three index combinations', 'O(n³)', 'def triples(n):\n    total = 0\n    for i in range(n):\n        for j in range(i):\n            for k in range(j):\n                total += k\n    return total'),
    ('cross distances', 'O(n · m)', 'def distances(xs, ys):\n    return sum(abs(x-y) for x in xs for y in ys)'),
    ('two recursive branches', 'Exponential', 'def paths(n):\n    if n <= 1:\n        return 1\n    return 2 * paths(n-1) + paths(n-2)'),
    ('linear recursive descent', 'O(n)', 'def descend(n):\n    if n <= 1:\n        return 1\n    return n + descend(n-1)'),
    ('binary search', 'O(log n)', 'def find(xs, value):\n    lo, hi = 0, len(xs)\n    while lo < hi:\n        mid = (lo+hi)//2\n        if xs[mid] < value:\n            lo = mid+1\n        else:\n            hi = mid\n    return lo'),
]


FINAL_CHECKS = [
    ('field access', 'O(1)', 'def second(v):\n    return v[1] + 11'),
    ('thirds counter', 'O(log n)', 'def divisions(x):\n    s = 0\n    while x > 4:\n        s += 1\n        x //= 3\n    return s'),
    ('bounded inner iterations', 'O(n)', 'def visit(n):\n    a = 1\n    for j in range(n):\n        for k in range(6):\n            a ^= j+k\n    return a'),
    ('mean absolute deviation', 'O(n)', 'def spread(v):\n    m = sum(v)/len(v)\n    return sum(abs(x-m) for x in v)'),
    ('sort timestamps', 'O(n log n)', 'def span(events):\n    events.sort()\n    return events[-1]-events[0]'),
    ('all index gaps', 'O(n²)', 'def gaps(data):\n    return [i-j for i in data for j in data]'),
    ('three-way product', 'O(n³)', 'def volume(a):\n    v=0\n    for i in a:\n        for j in a:\n            for k in a:\n                v += i*j*k\n    return v'),
    ('rectangular checksum', 'O(n · m)', 'def grid_sum(xs, ys):\n    total=0\n    for col in ys:\n        for row in xs:\n            total += row*col\n    return total'),
    ('staircase choices', 'Exponential', 'def climb(x):\n    if x <= 4:\n        return x\n    return climb(x-2) + climb(x-4)'),
    ('shrinking nested bound', 'O(n log n)', 'def schedule(n):\n    s=0\n    for i in range(n):\n        j=n\n        while j > 1:\n            s+=j\n            j//=2\n    return s'),
]


FOLLOWUP = [
    ('pair equality mask', 'O(n²)', 'def mask(xs):\n    return [left == right for left in xs for right in xs]'),
    ('filtered distances', 'O(n²)', 'def distances(xs):\n    return [abs(x-y) for x in xs for y in xs if x < y]'),
    ('constant inner width', 'O(n)', 'def lanes(xs):\n    return [x*j for x in xs for j in range(7)]'),
    ('rectangular table', 'O(n · m)', 'def table(a,b):\n    return [(x,y) for x in a for y in b]'),
    ('quartering per iteration', 'O(n log n)', 'def charges(n):\n    cost=0\n    for i in range(n):\n        t=n\n        while t>1:\n            t//=4\n            cost+=i+1\n    return cost'),
    ('shared geometric budget', 'O(n)', 'def budget(n):\n    t=n\n    result=0\n    for i in range(n):\n        result+=i\n        while t>2:\n            result+=1\n            t//=3\n    return result'),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    args = parser.parse_args()
    root = Path(__file__).parent / 'models'
    lab = Lab(root)
    model = ClassroomModel(root / 'classroom.npz')
    contest_path = root / 'contest.npz'
    contest = ContestModel(contest_path) if contest_path.exists() else None
    reference = {ast.dump(ast.parse(code)) for _, _, code in curriculum()}
    report = {}
    library = (Path(__file__).parent / 'static' / 'examples.js').read_text(encoding='utf8')
    demos = re.findall(r"\{ id: '([^']+)'.*?cost: '([^']+)'.*?code: \x60(.*?)\x60 \}", library, re.S)
    if not demos or len(demos) != library.count('{ id:'):
        raise ValueError('Example library format changed. Update the audit reader.')
    for key, snippets in [('demos', [(name, cost.replace('q · m', 'n · m'), code) for name, cost, code in demos]),
                          ('probes', PROBES), ('final_checks', FINAL_CHECKS), ('followup', FOLLOWUP)]:
        output = []
        for name, truth, code in snippets:
            tree = ast.parse(code)
            assert ast.dump(tree) not in reference
            result = lab.analyze(code)
            hybrid = result['models']['hybrid']
            adapted = model.predict(tree, result['features'], hybrid['probabilities'])
            output.append(dict(name=name, expected=truth, before=hybrid['label'],
                               after=(result['contest_evidence'] or adapted or result['contest'])['label'], routed=adapted is not None))
        report[key] = output
    raw = args.dataset.read_bytes()
    card = json.loads((root / 'evaluation.json').read_text(encoding='utf8'))
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    manifest = json.loads((root / 'split_manifest.json').read_text(encoding='utf8'))['test']
    with np.load(args.cache) as cache, np.load(root / 'heads.npz') as heads:
        assert hashlib.sha256(raw).hexdigest() == str(cache['sha256']) == card['dataset_sha256']
        vectors = cache['embeddings']
        before, after, truth = [], [], []
        routed = 0
        for entry in manifest:
            index = entry['row'] - 1
            tree = ast.parse(rows[index]['src'])
            features, details = extract(tree)
            inputs = model_inputs(vectors[index:index+1], np.array([features], dtype=np.float32))
            branches = {key: score(inputs[key], heads, key)[0] for key in MODES}
            probs = branches['hybrid']
            original = LABELS[probs.argmax()]
            adapted = model.predict(tree, details['features'], probs)
            before.append(original)
            scores = (contest.predict(rows[index]['src'], features, vectors[index:index+1], branches)
                      if contest and not adapted else np.mean([v.astype(float) for v in branches.values()], axis=0))
            top = scores.argmax()
            selected = adapted['index'] if adapted else top
            evidence = (cost_evidence(tree, indexed_only=selected == 2)
                        if selected == 0 or (not adapted and selected == 2) else None)
            after.append(LABELS[evidence[0]] if evidence else adapted['label'] if adapted else LABELS[top])
            truth.append(LABELS[CLASSES.index(entry['class'])])
            routed += int(adapted is not None)
    def metrics(guesses):
        f1 = []
        for label in LABELS:
            correct = sum(a == b == label for a, b in zip(guesses, truth))
            f1.append(2 * correct / (guesses.count(label) + truth.count(label)))
        return dict(accuracy=sum(a == b for a,b in zip(guesses, truth))/len(truth), macro_f1=float(np.mean(f1)))
    shifts = [dict(actual=a, predicted=b, before=sum(x == a and y == b for x, y in zip(truth, before)),
                   after=sum(x == a and y == b for x, y in zip(truth, after)))
              for a in LABELS for b in LABELS if a != b]
    shifts.sort(key=lambda row: row['before'], reverse=True)
    report['contest'] = dict(total=len(truth), routed=routed, before=metrics(before), after=metrics(after),
                             route='Contest classifier' if contest else 'Contest ensemble', common_errors=shifts[:5])
    (root / 'classroom_audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
    for key in ('demos', 'probes', 'final_checks', 'followup'):
        for row in report[key]:
            print(row['name'], row['expected'], row['before'], row['after'], row['routed'])
    print(report['contest'])


if __name__ == '__main__':
    main()
