"""Measure confident errors on small, independently reasoned diagnostic snippets."""

import json
from pathlib import Path

from app import Lab


# None means that a bound needs facts outside the snippet.
CASES = [
    ('fixed sensor readings', 'def sample(readings):\n    return sum(readings)',
     {'fixed_lengths': {'readings': 12}}, 'O(1)'),
    ('fixed gate string', "def gates(flags):\n    return flags.count('Y')",
     {'fixed_lengths': {'flags': 9}}, 'O(1)'),
    ('fixed inner and variable outer',
     'def total(rows, weights):\n    result=0\n    for row in rows:\n        for weight in weights:\n            result += row * weight\n    return result',
     {'fixed_lengths': {'weights': 16}}, 'O(n)'),
    ('named callback cost', 'def total(values, score):\n    return sum(score(value) for value in values)',
     {'callback_costs': {'score': 'unknown'}}, 'O(n · T(score))'),
    ('constant key cost', 'def rank(values, key):\n    return sorted(values, key=key)',
     {'callback_costs': {'key': 'constant'}}, 'O(n · log n)'),
    ('key scans another input', 'def best(items, weights, rank):\n    return max(items, key=rank)',
     {'callback_costs': {'rank': 'weights'}}, 'O(n · m)'),
    ('constant callback and fixed input', 'def visit_all(events, visit):\n    for event in events:\n        visit(event)',
     {'fixed_lengths': {'events': 7}, 'callback_costs': {'visit': 'constant'}}, 'O(1)'),
    ('externally supplied key', 'def last(rows, order):\n    return sorted(rows, key=order)[-1]', {}, None),
    ('grow while traversing',
     'def expand(jobs):\n    pending=jobs\n    for job in pending:\n        jobs.append(job)', {}, None),
    ('fixed length does not bound dynamic traversal',
     'def expand(queue):\n    for item in queue:\n        queue.extend([item])',
     {'fixed_lengths': {'queue': 5}}, None),
    ('ordinary single scan', 'def tally(values):\n    amount=0\n    for value in values:\n        amount += value\n    return amount',
     {}, 'O(n)'),
    ('ordinary sort', 'def top(values):\n    return sorted(values)[-1]', {}, 'O(n log n)'),
]


def canonical(label):
    return label.replace(' ', '').replace('·', '')


def summarize(rows, field):
    predictions = [row[field] for row in rows]
    comparable = [(row, prediction) for row, prediction in zip(rows, predictions) if row['expected'] is not None]
    return dict(
        correct_bounds=sum(canonical(prediction['label']) == canonical(row['expected'])
                           for row, prediction in comparable),
        confident_wrong=sum(prediction['confident'] and canonical(prediction['label']) != canonical(row['expected'])
                            for row, prediction in comparable),
        confident_without_bound=sum(prediction['confident'] for row, prediction in zip(rows, predictions)
                                    if row['expected'] is None),
        reviews=sum(prediction['kind'] == 'review' for prediction in predictions),
        conditional_bounds=sum(prediction['kind'] == 'conditional' for prediction in predictions),
    )


def evaluate():
    lab = Lab(Path(__file__).parent / 'models')
    rows = []
    for name, source, assumptions, expected in CASES:
        baseline = lab.analyze(source)
        result = lab.analyze(source, assumptions)
        model = result['classroom'] or result['contest']
        decision = result['decision']
        if assumptions and expected:
            assert decision['kind'] == 'conditional', name
            assert canonical(decision['label']) == canonical(expected), name
        if expected is None:
            assert decision['kind'] == 'review', name
        preview = lab.preview(source, assumptions)
        assert preview['symbolic'] == result['symbolic'] and preview['review'] == result['review'], name
        rows.append(dict(name=name, expected=expected, assumptions=assumptions,
                         candidate=dict(label=model['label'], confident=model['score'] >= .55 and model['gap'] >= .15,
                                        kind='model', score=round(model['score'], 4)),
                         auto_without_assumptions=baseline['decision'], auto=result['decision']))
    return dict(total=len(rows), rows=rows,
                summary={field: summarize(rows, field) for field in ('candidate', 'auto_without_assumptions', 'auto')})


if __name__ == '__main__':
    print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
