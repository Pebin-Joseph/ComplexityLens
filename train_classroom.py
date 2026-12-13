"""Build the classroom reference bank. No example-library source or labels are used."""

import ast
from pathlib import Path

import numpy as np

from classroom import representation
from encoder import Encoder
from heads import model_inputs, score
from structure import extract

ROOT = Path(__file__).parent / 'models'


def curriculum():
    rows = []
    def add(family, label, args, body):
        for name in ('measure', 'compute_value'):
            code = 'def ' + name + '(' + args + '):\n' + '\n'.join('    ' + s for s in body.splitlines())
            rows.append((family, label, code.replace('SELF(', name + '(')))
    add('last item', 0, 'data: list', 'return data[-1]')
    add('length arithmetic', 0, 'data: list', 'return 3 * len(data) + 7')
    add('scalar branch', 0, 'a, b', 'if a > b:\n    return a - b\nreturn b - a')
    add('fixed loop', 0, 'k', 'v = k\nfor j in range(5):\n    v += j\nreturn v')
    for divisor in (2, 3, 5):
        add('integer reduction '+str(divisor), 1, 'size', f'total = 1\nwhile size > 3:\n    size //= {divisor}\n    total += size\nreturn total')
    add('bit shifts', 1, 'size', 'acc = 0\nwhile size > 0:\n    acc += size & 1\n    size >>= 1\nreturn acc')
    add('find sentinel', 2, 'data: list', 'for item in data:\n    if item < 0:\n        return item\nreturn 0')
    add('builtin reduction', 2, 'data: list', 'return max(data)')
    add('sum transform', 2, 'data', 'return sum(x + 1 for x in data)')
    add('set lookups', 2, 'data, keys: set', 'v = 0\nfor x in data:\n    if x in keys:\n        v += x\nreturn v')
    add('decrement recurrence', 2, 'k', 'if k < 3:\n    return 0\nreturn 1 + SELF(k-2)')
    add('recursive product', 2, 'k', 'if k < 2:\n    return 1\nreturn k * SELF(k-1)')
    add('cartesian list', 7, 'rows, cols', 'return [(r, c) for r in rows for c in cols]')
    add('cartesian predicate', 7, 'rows, cols', 'return sum(1 for r in rows for c in cols if r == c)')
    add('same-sequence pairs', 4, 'data', 'return sum(i*j for i in data for j in data)')
    for depth in (1, 2, 3):
        for op in ('add', 'condition', 'index'):
            lines = ['acc = 3']
            for i in range(depth):
                iterable = 'range(len(data))' if op == 'index' else 'data'
                lines.append('    ' * i + f'for p{i} in {iterable}:')
            indent = '    ' * depth
            if op == 'condition':
                lines.extend([indent + 'if p0 < 5:', indent + '    acc += 2'])
            else:
                lines.append(indent + 'acc += p0')
            lines.append('return acc')
            add(f'{depth} traversals {op}', (2, 4, 5)[depth-1], 'data: list', '\n'.join(lines))
    add('fixed column width', 2, 'data', 'v = 0\nfor x in data:\n    for j in range(4):\n        v += x + j\nreturn v')
    add('order statistics', 3, 'data', 'values = sorted(data)\nreturn values[len(values) // 3]')
    add('in-place ordering', 3, 'data: list', 'data.sort()\nreturn data')
    add('ordered reduction', 3, 'data: list', 'ordered = sorted(data)\nv = 0\nfor item in ordered:\n    v += item\nreturn v')
    add('front consumption', 4, 'data', 'items = list(data)\nwhile items:\n    items.pop(0)\nreturn items')
    add('front collection', 4, 'items: list', 'seen = []\nwhile items:\n    seen.append(items.pop(0))\nreturn seen')
    for step in (2, 3, 4):
        add('overlapping recurrence '+str(step), 6, 'size', f'if size <= {step}:\n    return 1\nreturn SELF(size - 1) + SELF(size - {step})')
    add('two sequences', 7, 'left, right', 'v = 0\nfor a in left:\n    for b in right:\n        v += a - b\nreturn v')
    add('filter list probes', 7, 'candidates, pool: list', 'out = []\nfor c in candidates:\n    if c not in pool:\n        out.append(c)\nreturn out')
    add('rescan ranges', 7, 'data: list, intervals', 'v = 0\nfor start, stop in intervals:\n    v += sum(data[start:stop])\nreturn v')
    add('slice totals', 7, 'data: list, cuts', 'out = []\nfor stop in cuts:\n    out.append(sum(data[:stop]))\nreturn out')
    add('pair sums materialized', 4, 'data', 'return [a+b for a in data for b in data]')
    add('filtered pair products', 4, 'data', 'return [a*b for a in data for b in data if a != b]')
    add('fixed repeats', 2, 'data', 'return [a+i for a in data for i in range(4)]')
    add('mapped list', 2, 'data', 'return [a+1 for a in data]')
    add('restart integer reduction', 3, 'k', 'v = 0\nfor x in range(k):\n    remaining = k\n    while remaining > 2:\n        v ^= x\n        remaining //= 3\nreturn v')
    add('repeated bit count', 3, 'k', 'v = 0\nfor x in range(k):\n    bits = k\n    while bits > 0:\n        v += bits & 1\n        bits >>= 1\nreturn v')
    add('shared countdown', 2, 'k', 'left = k\nv = 0\nfor x in range(k):\n    while left > 1:\n        left //= 2\n        v += x\nreturn v')
    return rows


def main():
    samples = curriculum()
    encoder = Encoder(ROOT)
    vectors = []
    with np.load(ROOT / 'heads.npz') as heads:
        for family, label, code in samples:
            tree = ast.parse(code)
            ast_vector, details = extract(tree)
            embedding = encoder.embed(encoder.tokens([code]))
            x = model_inputs(embedding, np.array([ast_vector], dtype=np.float32))
            hybrid = score(x['hybrid'], heads, 'hybrid')[0]
            vectors.append(representation(tree, details['features'], hybrid))
    np.savez_compressed(ROOT / 'classroom.npz', vectors=np.stack(vectors),
                        labels=[s[1] for s in samples], families=[s[0] for s in samples])
    print(f'{len(samples)} training examples, {len(set(s[0] for s in samples))} families')


if __name__ == '__main__':
    main()
