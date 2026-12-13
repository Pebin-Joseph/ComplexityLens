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
    if params & {'sorted', 'len', 'min'}:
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
    if not isinstance(expr, ast.ListComp) or len(expr.generators) != 1:
        return None
    clause = expr.generators[0]
    if (clause.ifs or clause.is_async or not isinstance(clause.target, ast.Name)
            or not isinstance(clause.iter, ast.Name) or clause.iter.id not in params
            or clause.target.id in params):
        return None
    bisects = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
               and node.module == 'bisect' and node.level == 0 for alias in node.names
               if alias.name in {'bisect', 'bisect_left', 'bisect_right'}}
    sorted_names = set()
    for stmt in body[:-1]:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)):
            return None
        target, call = stmt.targets[0].id, stmt.value
        if (target in bisects or target in {'sorted', 'len'} or target in {clause.target.id, clause.iter.id}
                or not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
                or len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Name)):
            return None
        if call.func.id == 'sorted' and call.args[0].id in params:
            sorted_names.add(target)
        elif call.func.id != 'len' or call.args[0].id not in sorted_names:
            return None
        else:
            sorted_names.discard(target)
    if any(not isinstance(node, (ast.BinOp, ast.Name, ast.Load, ast.Constant, ast.Call, ast.Add, ast.Sub, ast.Mult))
           for node in ast.walk(expr.elt)):
        return None
    calls = [node for node in ast.walk(expr.elt) if isinstance(node, ast.Call)]
    if sorted_names and calls and all(isinstance(c.func, ast.Name) and c.func.id in bisects and
            len(c.args) == 2 and not c.keywords and isinstance(c.args[0], ast.Name) and
            c.args[0].id in sorted_names and isinstance(c.args[1], ast.Name) and
            c.args[1].id == clause.target.id for c in calls):
        return 3, 'Sorting and one binary search per query cost O(n log n) when both input lengths scale together.'
    return None
