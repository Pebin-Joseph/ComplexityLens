"""Recognize narrow contest idioms whose collection work is explicit."""

import ast


def growing_sorted_insertions(tree, fn, params):
    """Find repeated bisect insertions into a local list without a removal path."""
    names = set()
    modules = set()
    insertion_names = {'insort', 'insort_left', 'insort_right'}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == 'bisect' and node.level == 0:
            names.update(alias.asname or alias.name for alias in node.names if alias.name in insertion_names)
        if isinstance(node, ast.Import):
            modules.update(alias.asname or alias.name for alias in node.names if alias.name == 'bisect')
    if not (names or modules):
        return None
    established = set()
    for statement in fn.body:
        if (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name) and isinstance(statement.value, ast.List)):
            established.add(statement.targets[0].id)
            continue
        if not isinstance(statement, ast.For):
            continue
        if not isinstance(statement.iter, ast.Name) or statement.iter.id not in params or statement.orelse:
            continue
        nodes = set(ast.walk(statement))
        for call in (node for node in nodes if isinstance(node, ast.Call)):
            method = call.func
            imported = (isinstance(method, ast.Name) and method.id in names or
                        isinstance(method, ast.Attribute) and method.attr in insertion_names
                        and isinstance(method.value, ast.Name) and method.value.id in modules)
            if not (imported and len(call.args) == 2 and not call.keywords
                    and isinstance(call.args[0], ast.Name) and call.args[0].id in established):
                continue
            target = call.args[0].id
            tracked = names | modules | {target, statement.iter.id}
            stored = [n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))]
            if stored.count(target) != 1 or any(name in stored for name in tracked - {target}):
                continue
            if params & (names | modules | {target}) or any(isinstance(n, (
                    ast.Break, ast.Continue, ast.Return, ast.While, ast.Lambda, ast.Try, ast.FunctionDef,
                    ast.AsyncFor, ast.comprehension)) or isinstance(n, ast.For) and n is not statement
                    for n in nodes):
                continue
            allowed_reads = set()
            for expression in (n for n in ast.walk(fn) if isinstance(n, ast.Call)):
                callee = expression.func
                search = (isinstance(callee, ast.Name) and callee.id == 'len'
                          or isinstance(callee, ast.Name) and any(
                              isinstance(imp, ast.ImportFrom) and imp.module == 'bisect' and imp.level == 0
                              and any((a.asname or a.name) == callee.id and
                                      a.name in {'bisect', 'bisect_left', 'bisect_right', *insertion_names} for a in imp.names)
                              for imp in tree.body)
                          or isinstance(callee, ast.Attribute) and isinstance(callee.value, ast.Name)
                          and callee.value.id in modules and callee.attr in {'bisect', 'bisect_left', 'bisect_right', *insertion_names})
                if search and expression.args and isinstance(expression.args[0], ast.Name):
                    allowed_reads.add(expression.args[0])
            for expression in ast.walk(fn):
                if isinstance(expression, ast.Subscript) and isinstance(expression.ctx, ast.Load):
                    allowed_reads.add(expression.value)
            if any(isinstance(n, ast.Name) and n.id == target and isinstance(n.ctx, ast.Load)
                   and n not in allowed_reads for n in ast.walk(fn)):
                continue
            return 4, ('Repeated sorted insertion into a growing list can shift a linear number of entries '
                       'per insert, giving O(q²) worst-case work over q operations when insertions can grow the list.')
    return None


def indexed_position_cost(tree, fn, params, bisects):
    """Track append-only buckets built from increasing enumeration indices."""
    mapping, build, *queries = fn.body if len(fn.body) >= 3 else (None, None)
    factories = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
                 and node.module == 'collections' and node.level == 0 for alias in node.names
                 if alias.name == 'defaultdict'}
    if not (isinstance(mapping, ast.Assign) and len(mapping.targets) == 1
            and isinstance(mapping.targets[0], ast.Name) and isinstance(mapping.value, ast.Call)
            and isinstance(mapping.value.func, ast.Name) and mapping.value.func.id in factories
            and not mapping.value.keywords and len(mapping.value.args) == 1
            and isinstance(mapping.value.args[0], ast.Name) and mapping.value.args[0].id == 'list'
            and isinstance(build, ast.For) and not build.orelse and len(build.body) == 1
            and isinstance(build.target, ast.Tuple) and len(build.target.elts) == 2
            and all(isinstance(item, ast.Name) for item in build.target.elts)):
        return None
    bucket = mapping.targets[0].id
    index, key = (item.id for item in build.target.elts)
    protected = factories | bisects | params | {'enumerate', 'list', 'len'}
    if len({bucket, index, key}) != 3 or {bucket, index, key} & protected or params & (factories | {'list', 'enumerate'}):
        return None
    iterator = build.iter
    if not (isinstance(iterator, ast.Call) and isinstance(iterator.func, ast.Name)
            and iterator.func.id == 'enumerate' and not iterator.keywords and 1 <= len(iterator.args) <= 2
            and isinstance(iterator.args[0], ast.Name) and iterator.args[0].id in params
            and (len(iterator.args) == 1 or isinstance(iterator.args[1], ast.Constant)
                 and type(iterator.args[1].value) is int)):
        return None
    append = build.body[0]
    expected = ast.parse(f'{bucket}[{key}].append({index})').body[0]
    if ast.dump(append) != ast.dump(expected):
        return None
    nodes = list(ast.walk(ast.Module(body=queries, type_ignores=[])))
    loops = [n for n in nodes if isinstance(n, (ast.For, ast.AsyncFor, ast.While, ast.comprehension))]
    if len(loops) != 1 or not isinstance(loops[0], (ast.For, ast.comprehension)):
        return None
    loop = loops[0]
    if (not isinstance(loop.iter, ast.Name) or loop.iter.id not in params
            or any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in protected | {bucket}
                   for n in ast.walk(loop.target))):
        return None
    if isinstance(loop, ast.comprehension) and loop.is_async:
        return None
    repeated = set(ast.walk(loop)) if isinstance(loop, ast.For) else {
        child for n in nodes if isinstance(n, (ast.ListComp, ast.GeneratorExp))
        and loop in n.generators for child in ast.walk(n.elt)}
    found = False
    for node in nodes:
        if isinstance(node, (ast.Lambda, ast.Slice, ast.Pow, ast.Yield, ast.YieldFrom)):
            return None
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and node.id in protected | {bucket}:
            return None
        if isinstance(node, (ast.Subscript, ast.Attribute)) and not isinstance(node.ctx, ast.Load):
            return None
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name) or node.keywords:
            return None
        if node.func.id in bisects:
            first = node.args[0] if len(node.args) == 2 else None
            if (node not in repeated or not isinstance(first, ast.Subscript)
                    or not isinstance(first.value, ast.Name) or first.value.id != bucket):
                return None
            found = True
        elif node.func.id != 'len' or len(node.args) != 1:
            return None
    if found:
        return 3, ('Building ordered position lists takes O(n) under ordinary hashing. Each query searches '
                   'a bucket in O(log n), giving O(n + q log n), or O(n log n) when both lengths scale together.')
    return None


def cost_evidence(tree, *, indexed_only=False):
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(functions) != 1 or any(not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef)) for n in tree.body):
        return None
    fn = functions[0]
    if fn.decorator_list:
        return None
    params = {arg.arg for arg in fn.args.args}
    insertion = growing_sorted_insertions(tree, fn, params)
    if insertion:
        return insertion
    if params & {'sorted', 'len', 'min', 'set', 'sum', 'max', 'abs', 'float'}:
        return None
    bisects = {alias.asname or alias.name for node in tree.body if isinstance(node, ast.ImportFrom)
               and node.module == 'bisect' and node.level == 0 for alias in node.names
               if alias.name in {'bisect', 'bisect_left', 'bisect_right'}}
    indexed = indexed_position_cost(tree, fn, params, bisects) if bisects and not params & bisects else None
    if indexed_only or indexed:
        return indexed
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
