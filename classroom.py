"""Local supervised adaptation for short, single-function Python programs."""

import ast
from pathlib import Path

import numpy as np

from heads import LABELS

CLASSES = (*LABELS[:6], 'Exponential', 'O(n · m)')
SIGNALS = ('growing loop depth', 'log updates', 'sorts', 'self calls', 'nested membership',
           'list membership', 'hash membership', 'queue scans', 'nested bulk operations', 'slices',
           'bulk operations', 'fixed loops', 'comprehensions', 'generator clauses', 'loop depth')
WEIGHTS = np.array([3, 4, 4, 3, 2, 3, 2, 5, 2, 2, 1.8, .6, 1, 1.4, .6])
ALLOWED_CALLS = {'len', 'range', 'sum', 'max', 'min', 'abs', 'sorted', 'sort', 'list', 'tuple',
                 'enumerate', 'append', 'pop', 'set', 'any', 'all', 'zip', 'reversed'}


def representation(tree, counts, hybrid_scores):
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef) or counts['nodes'] > 160:
        return None
    fn = tree.body[0]
    if fn.decorator_list or counts['functions'] != 1:
        return None
    nodes = list(ast.walk(fn))
    if counts['while loops'] and not (counts['log updates'] or counts['queue scans']):
        return None
    if counts['self calls']:
        # Limit recursion comparisons to simple decrementing scalar arguments.
        calls = [n for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == fn.name]
        if any(len(c.args) != 1 or not isinstance(c.args[0], ast.BinOp) or not isinstance(c.args[0].op, ast.Sub)
               or not isinstance(c.args[0].right, ast.Constant) or type(c.args[0].right.value) is not int
               or c.args[0].right.value < 1 for c in calls):
            return None
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Lambda, ast.Yield, ast.Pow)):
            return None
        if isinstance(node, ast.Call):
            name = getattr(node.func, 'id', getattr(node.func, 'attr', ''))
            if name != fn.name and name not in ALLOWED_CALLS:
                return None
    # Independent parameter iterables help distinguish a Cartesian product from repeated scans of one input.
    params = {a.arg for a in fn.args.args + fn.args.posonlyargs}
    sources = set()
    for node in nodes:
        if isinstance(node, (ast.For, ast.comprehension)):
            sources.update(item.id for item in ast.walk(node.iter) if isinstance(item, ast.Name) and item.id in params)
        if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            sources.update(item.id for value in node.comparators for item in ast.walk(value) if isinstance(item, ast.Name) and item.id in params)
    signals = np.array([min(3, counts[k]) for k in SIGNALS], dtype=float) * WEIGHTS
    independent = counts['growing loop depth'] >= 2 or counts['generator clauses'] >= 2 or counts['nested membership']
    from structure import fixed_loop
    clauses = max((sum(not fixed_loop(g) for g in item.generators)
                   for item in nodes if isinstance(item, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))), default=0)
    # A geometric loop restarted from an input inside each traversal can repeat its log cost.
    restarted = False
    for outer in (item for item in nodes if isinstance(item, ast.For) and not fixed_loop(item)):
        resets = set()
        for stmt in outer.body:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Name) and stmt.value.id in params:
                resets.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
            if isinstance(stmt, ast.While) and counts['log updates']:
                tested = {n.id for n in ast.walk(stmt.test) if isinstance(n, ast.Name)}
                restarted |= bool(resets & tested)
    return np.r_[signals, 3 * int(bool(independent and len(sources) > 1)), clauses * 3, restarted * 4, np.asarray(hybrid_scores) * .5]


class ClassroomModel:
    def __init__(self, path: Path):
        with np.load(path, allow_pickle=False) as data:
            self.vectors = data['vectors']
            self.labels = data['labels']
            self.families = data['families']

    def predict(self, tree, counts, hybrid_scores):
        vector = representation(tree, counts, hybrid_scores)
        if vector is None:
            return None
        distance = np.linalg.norm(self.vectors - vector, axis=1)
        # One vote per training family prevents spelling variants from voting multiple times.
        nearest = []
        seen = set()
        for idx in np.argsort(distance, kind='stable'):
            family = self.families[idx]
            if family not in seen:
                nearest.append(idx)
                seen.add(family)
            if len(nearest) == 3:
                break
        weights = 1 / (.2 + distance[nearest]) ** 2
        votes = np.bincount(self.labels[nearest], weights=weights, minlength=len(CLASSES))
        votes /= votes.sum()
        winner = int(votes.argmax())
        if distance[nearest[0]] > 3 or votes[winner] < .64:
            return None
        return {'label': CLASSES[winner], 'labels': CLASSES, 'index': winner, 'score': float(votes[winner]),
                'probabilities': votes.tolist(), 'gap': float(np.sort(votes)[-1] - np.sort(votes)[-2]),
                'name': 'Classroom estimate', 'family': str(self.families[nearest[0]])}
