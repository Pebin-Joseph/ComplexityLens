"""Recognize narrow contest idioms whose collection work is explicit."""

import ast


def cost_evidence(tree):
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(functions) != 1 or any(not isinstance(n, (ast.ImportFrom, ast.FunctionDef)) for n in tree.body):
        return None
    fn = functions[0]
    if fn.decorator_list:
        return None
    params = {arg.arg for arg in fn.args.args}
    if params & {'sorted', 'len', 'min', 'set', 'sum', 'max', 'abs', 'float'}:
        return None
    body = fn.body
    if not isinstance(body[-1], ast.Return):
        return None
    expr = body[-1].value
    if len(body) == 1 and isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == 'min':
        if len(expr.args) == 1 and not expr.keywords and isinstance(expr.args[0], ast.GeneratorExp):
            gen = expr.args[0]
            # Match the trailing-zero idiom structurally, with arbitrary iterator names.
            if len(gen.generators) == 1:
                clause = gen.generators[0]
                if (isinstance(clause.target, ast.Name) and isinstance(clause.iter, ast.Name)
                        and clause.iter.id in params and not clause.ifs and not clause.is_async):
                    name = clause.target.id
                    pattern = ast.parse(f'({name} & -{name}).bit_length() - 1', mode='eval').body
                    if ast.dump(gen.elt) == ast.dump(pattern):
                        return 2, 'One pass computes trailing zeros for each bounded-width integer.'
    set_work = any(isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                   and call.func.id == 'set' and len(call.args) == 1 and not call.keywords
                   and isinstance(call.args[0], ast.Name) and call.args[0].id in params
                   for call in ast.walk(expr))
    if len(body) == 1 and set_work and not any(
            isinstance(node, (ast.comprehension, ast.Lambda, ast.Pow, ast.Mult))
            or isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in {'set', 'len'})
            for node in ast.walk(expr)):
        return 2, 'Building a set visits every input item, assuming ordinary hashing.'

    bisects = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
               and node.module == 'bisect' and node.level == 0 for alias in node.names
               if alias.name in {'bisect', 'bisect_left', 'bisect_right'}}
    if not bisects or params & bisects:
        return None
    sorted_names = set()
    protected = params | bisects | {'sorted', 'len', 'sum', 'abs', 'min', 'max', 'float'}
    setup = []
    for stmt in body:
        if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Name)
                and stmt.value.func.id == 'sorted' and len(stmt.value.args) == 1 and not stmt.value.keywords
                and isinstance(stmt.value.args[0], ast.Name) and stmt.value.args[0].id in params
                and stmt.targets[0].id not in protected - params):
            sorted_names.add(stmt.targets[0].id)
            setup.append(stmt)
        else:
            break
    if not sorted_names:
        return None
    residual = ast.Module(body=body[len(setup):], type_ignores=[])
    nodes = list(ast.walk(residual))
    loops = [node for node in nodes if isinstance(node, (ast.comprehension, ast.For, ast.While, ast.AsyncFor))]
    if len(loops) != 1 or not isinstance(loops[0], (ast.For, ast.comprehension)):
        return None
    loop = loops[0]
    if (not isinstance(loop.iter, ast.Name) or loop.iter.id not in params | sorted_names
            or not isinstance(loop.target, ast.Name) or loop.target.id in protected | sorted_names):
        return None
    if isinstance(loop, ast.comprehension) and loop.is_async:
        return None
    loop_nodes = set(ast.walk(loop)) if isinstance(loop, ast.For) else {
        child for parent in nodes if isinstance(parent, (ast.ListComp, ast.GeneratorExp))
        and loop in parent.generators for child in ast.walk(parent.elt)}
    found = False
    for node in nodes:
        if isinstance(node, (ast.Lambda, ast.List, ast.Dict, ast.Set, ast.Slice, ast.Pow, ast.Yield, ast.YieldFrom)):
            return None
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and node.id in protected | sorted_names:
            return None
        if isinstance(node, (ast.Subscript, ast.Attribute)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            return None
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name) or node.keywords:
            return None
        name = node.func.id
        if name in bisects:
            if (node not in loop_nodes or len(node.args) != 2 or not isinstance(node.args[0], ast.Name)
                    or node.args[0].id not in sorted_names or not isinstance(node.args[1], ast.Name)
                    or node.args[1].id != loop.target.id):
                return None
            found = True
        elif name not in {'len', 'sum', 'abs', 'min', 'max', 'float'}:
            return None
        elif name in {'sum', 'min', 'max'} and node in loop_nodes and len(node.args) == 1:
            # Reduction over a collection inside the loop has its own growing cost.
            return None
    if found:
        return 3, 'Sorting and repeated binary search cost O(n log n) when the input lengths scale together.'
    return None
