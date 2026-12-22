"""Recognize the canonical inclusive-bound binary search for its walkthrough."""

import ast


def binary_search_bound(function, assumptions):
    args = function.args
    positional = args.posonlyargs + args.args
    if (len(positional) != 2 or function.decorator_list or args.defaults
            or args.kwonlyargs or args.vararg or args.kwarg or len(function.body) != 4):
        return None
    values, target = (arg.arg for arg in positional)
    start, end, loop, missing = function.body
    if not isinstance(loop, ast.While) or len(loop.body) != 2:
        return None
    mid, branch = loop.body
    if any(not isinstance(node, ast.Assign) or len(node.targets) != 1
           or not isinstance(node.targets[0], ast.Name) for node in (start, end, mid)):
        return None
    lo, hi, pivot = (node.targets[0].id for node in (start, end, mid))
    if len({values, target, lo, hi, pivot, 'len'}) != 6:
        return None
    template = ast.parse(f"""{lo} = 0
{hi} = len({values}) - 1
while {lo} <= {hi}:
    {pivot} = ({lo} + {hi}) // 2
    if {values}[{pivot}] == {target}:
        return {pivot}
    elif {values}[{pivot}] < {target}:
        {lo} = {pivot} + 1
    else:
        {hi} = {pivot} - 1
return -1
""")
    actual = ast.Module(body=function.body, type_ignores=[])
    if ast.dump(actual) != ast.dump(template):
        return None
    fixed = assumptions.get('fixed_lengths', {}).get(values)
    bound = 'O(1)' if fixed is not None else 'O(log n)'
    right = branch.orelse[0]
    left = right.orelse[0]
    return dict(
        bound=bound,
        inputs={} if fixed is not None else {'n': f'len({values})'},
        assumptions=[] if fixed is None else [f'len({values}) = {fixed}'],
        conditions='Assumes a sorted ascending sequence with constant-time indexing and comparisons.',
        steps=[dict(line=loop.lineno, detail='Each unsuccessful comparison discards at least half the remaining interval.')],
        work=[dict(line=loop.lineno, kind='Time', detail='Repeatedly halve the search range', bound=bound)],
        space=dict(output='O(1)', auxiliary='O(1)', conditions='Returns one index and keeps three scalar indices. Input storage is excluded.'),
        binary_scene=dict(start=start.lineno, loop=loop.lineno, midpoint=mid.lineno,
                          found=branch.body[0].lineno, right=right.body[0].lineno,
                          left=left.lineno, missing=missing.lineno),
    )
