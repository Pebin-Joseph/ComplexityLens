"""Evidence-aware calibration for the linear versus linearithmic class pair."""

import ast

import numpy as np

from structure import call_name


def cues(source):
    tree = ast.parse(source)
    sort, bisect, heap = False, False, False
    stack = [(tree, False)]
    while stack:
        node, repeated = stack.pop()
        if isinstance(node, ast.Call):
            name = call_name(node)
            if name in {'sort', 'sorted'}:
                argument = node.args[0] if name == 'sorted' and node.args else getattr(node.func, 'value', None)
                sort |= argument is not None and not isinstance(argument, (ast.List, ast.Tuple, ast.Set, ast.Constant))
            bisect |= repeated and name in {'bisect', 'bisect_left', 'bisect_right'}
            heap |= repeated and name in {'heappush', 'heappop', 'heappushpop', 'heapreplace'}
        inside = repeated or isinstance(node, (ast.For, ast.While, ast.AsyncFor, ast.ListComp,
                                                 ast.SetComp, ast.DictComp, ast.GeneratorExp))
        stack.extend((child, inside) for child in ast.iter_child_nodes(node))
    return np.array([sort, bisect, heap], dtype=bool)


def adjust(scores, signals, coefficients):
    """Only revise cases where the original top two are linear and linearithmic."""
    scores = np.asarray(scores, dtype=float)
    result = scores.copy()
    if set(np.argsort(scores)[-2:]) != {2, 3}:
        return result
    # Move only the original probability mass assigned to the two competing classes.
    bias = float(signals @ coefficients)
    mass = scores[2] + scores[3]
    odds = np.log(max(scores[3], 1e-12) / max(scores[2], 1e-12)) + bias
    result[3] = mass / (1 + np.exp(-odds))
    result[2] = mass - result[3]
    return result
