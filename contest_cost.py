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


def scan_expression(expr, params):
    """Recognize independent flat reductions with constant work per scalar item."""
    reductions = {'sum', 'min', 'max', 'all', 'any'}
    def classify(node):
        if isinstance(node, ast.Constant):
            return 0
        if isinstance(node, (ast.Tuple, ast.BinOp)):
            if isinstance(node, ast.Tuple) and node is not expr:
                return None
            if isinstance(node, ast.BinOp) and not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv)):
                if not (isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant) and node.right.value == 0.5):
                    return None
            parts = node.elts if isinstance(node, ast.Tuple) else [node.left, node.right]
            costs = [classify(part) for part in parts]
            if all(cost is not None for cost in costs):
                return max(costs, default=0)
        if not isinstance(node, ast.Call) or node.keywords or len(node.args) != 1:
            return None
        arg = node.args[0]
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'count':
            if (isinstance(node.func.value, ast.Name) and node.func.value.id in params
                    and isinstance(arg, ast.Constant) and isinstance(arg.value, (int, str))):
                return 1
        if not isinstance(node.func, ast.Name) or node.func.id in params:
            return None
        if isinstance(arg, ast.Name) and arg.id in params:
            return 0 if node.func.id == 'len' else 1 if node.func.id in reductions else None
        if node.func.id not in reductions or not isinstance(arg, ast.GeneratorExp) or len(arg.generators) != 1:
            return None
        clause = arg.generators[0]
        if (clause.ifs or clause.is_async or not isinstance(clause.iter, ast.Name)
                or clause.iter.id not in params or not isinstance(clause.target, ast.Name)):
            return None
        for item in ast.walk(arg.elt):
            if isinstance(item, ast.Name) and item.id not in {clause.target.id, 'abs'}:
                return None
            if isinstance(item, ast.Call) and not (isinstance(item.func, ast.Name) and item.func.id == 'abs'
                    and 'abs' not in params and clause.target.id != 'abs' and len(item.args) == 1 and not item.keywords):
                return None
            if not isinstance(item, (ast.Name, ast.Load, ast.Constant, ast.Call, ast.BinOp, ast.Add, ast.Sub, ast.Mult)):
                return None
        return 1
    return classify(expr) == 1


def reduction_evidence(expr, params):
    """Compose costs only across scalar expressions with known iteration bounds."""
    def named(node, name):
        return isinstance(node, ast.Name) and node.id == name and name not in params

    def sequence(node):
        return isinstance(node, ast.Name) and node.id in params

    def call(node, name):
        return (isinstance(node, ast.Call) and named(node.func, name)
                and len(node.args) == 1 and not node.keywords)

    def indices(node):
        if call(node, 'range') and call(node.args[0], 'len') and sequence(node.args[0].args[0]):
            return node.args[0].args[0].id

    def cost(node, scalars, indexed=None, character=None):
        def sub(value):
            return cost(value, scalars, indexed, character)

        if isinstance(node, ast.Constant) or isinstance(node, ast.Name) and node.id in scalars:
            return 0
        if call(node, 'len') and sequence(node.args[0]):
            return 0
        if isinstance(node, ast.Subscript) and sequence(node.value) and sub(node.slice) == 0:
            return 0
        if isinstance(node, ast.Subscript) and call(node.value, 'sorted') and sub(node.slice) == 0:
            arg = node.value.args[0]
            if sequence(arg) or call(arg, 'set') and sequence(arg.args[0]):
                return 3
        if call(node, 'abs'):
            return sub(node.args[0])
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == character
                and node.func.attr in {'isupper', 'islower', 'isdigit', 'isalpha'}
                and not node.args and not node.keywords):
            return 0
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return sub(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.FloorDiv, ast.Mult, ast.Mod)):
            parts = [node.left, node.right]
        elif isinstance(node, ast.Compare):
            if not all(isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)) for op in node.ops):
                return None
            parts = [node.left, *node.comparators]
        elif isinstance(node, ast.IfExp):
            parts = [node.test, node.body, node.orelse]
        else:
            parts = []
        if parts:
            costs = [sub(part) for part in parts]
            return max(costs) if None not in costs else None
        if not isinstance(node, ast.Call) or len(node.args) != 1 or not isinstance(node.func, ast.Name):
            return None
        arg = node.args[0]
        if (indexed and node.func.id in {'min', 'max', 'sum'} - params and not node.keywords
                and isinstance(arg, ast.Subscript) and sequence(arg.value) and arg.value.id == indexed[1]
                and isinstance(arg.slice, ast.Slice) and arg.slice.step is None):
            bounds = arg.slice
            if (bounds.lower is None) != (bounds.upper is None):
                end = bounds.lower or bounds.upper
                # Accept i and i +/- a constant, excluding bounded endpoints like i % 2.
                if (isinstance(end, ast.BinOp) and isinstance(end.op, (ast.Add, ast.Sub))
                        and isinstance(end.right, ast.Constant) and type(end.right.value) is int):
                    end = end.left
                if isinstance(end, ast.Name) and end.id == indexed[0]:
                    return 2
        source = indices(arg)
        if (source and node.func.id in {'min', 'max'} - params and len(node.keywords) == 1
                and node.keywords[0].arg == 'key' and not indexed and not character):
            key = node.keywords[0].value
            if (isinstance(key, ast.Lambda) and len(key.args.args) == 1 and not key.args.defaults
                    and not key.args.posonlyargs and not key.args.kwonlyargs
                    and not key.args.vararg and not key.args.kwarg):
                name = key.args.args[0].arg
                if name not in params | {'abs', 'len'} and cost(key.body, (params - {source}) | {name}) == 0:
                    return 2
        if node.func.id not in {'sum', 'min', 'max', 'all', 'any'} - params or node.keywords:
            return None
        if not isinstance(arg, ast.GeneratorExp) or len(arg.generators) != 1 or indexed or character:
            return None
        clause = arg.generators[0]
        if clause.ifs or clause.is_async:
            return None
        target = clause.target
        if isinstance(target, ast.Name) and indices(clause.iter) and target.id not in params:
            inner = cost(arg.elt, {target.id}, (target.id, indices(clause.iter)))
            return {0: 2, 2: 4}.get(inner)
        if (call(clause.iter, 'enumerate') and sequence(clause.iter.args[0]) and isinstance(target, ast.Tuple)
                and len(target.elts) == 2 and all(isinstance(n, ast.Name) for n in target.elts)):
            i, c = (n.id for n in target.elts)
            if len({i, c}) == 2 and not {i, c} & params and cost(arg.elt, {i, c}, character=c) == 0:
                return 2
        return None

    rank = cost(expr, set())
    reasons = {2: 'The reduction visits up to n items with constant work per scalar item.',
               3: 'Sorting the input dominates scalar indexing and arithmetic in the comparison model.',
               4: 'Across n iterations the prefix or suffix lengths sum to quadratic work.'}
    return (rank, reasons[rank]) if rank in reasons else None


def routed_cost(tree, selected, classroom):
    if len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef):
        fn = tree.body[0]
        params = {arg.arg for arg in fn.args.args + fn.args.posonlyargs + fn.args.kwonlyargs}
        if not fn.decorator_list and not fn.args.vararg and not fn.args.kwarg and isinstance(fn.body[-1], ast.Return) and fn.body[-1].value is not None:
            expr = fn.body[-1].value
            if len(fn.body) == 2 and isinstance(fn.body[0], ast.Assert):
                test = fn.body[0].test
                if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
                    return None
                length, bound = test.left, test.comparators[0]
                if isinstance(length, ast.Constant):
                    length, bound = bound, length
                if (isinstance(bound, ast.Constant) and type(bound.value) is int
                        and bound.value >= 0 and isinstance(length, ast.Call)
                        and isinstance(length.func, ast.Name) and length.func.id == 'len'
                        and len(length.args) == 1 and not length.keywords and isinstance(length.args[0], ast.Name)
                        and length.args[0].id in params and scan_expression(expr, {length.args[0].id})
                        and not params & {'len', 'sum', 'min', 'max', 'all', 'any', 'abs'}):
                    return 0, (f"The assertion fixes the length of {length.args[0].id} at {bound.value}, "
                               "so its scans take constant time.")
            if len(fn.body) == 1 and selected in (0, 2):
                reason = reduction_evidence(expr, params)
                if reason and reason[0] > selected:
                    return reason
    if selected in (0, 2) and len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef):
        fn = tree.body[0]
        if (not fn.decorator_list and len(fn.body) == 1 and isinstance(fn.body[0], ast.Return)
                and not fn.args.vararg and not fn.args.kwarg):
            params = {arg.arg for arg in fn.args.args + fn.args.posonlyargs + fn.args.kwonlyargs}
            # Numeric operations are constant cost under the contest scalar model.
            # A single iterable argument to min/max instead requires a scan.
            def numeric(node):
                if isinstance(node, ast.Name):
                    return node.id in params
                if isinstance(node, ast.Constant):
                    return type(node.value) in (int, float)
                if isinstance(node, ast.BinOp):
                    return (isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod))
                            and numeric(node.left) and numeric(node.right))
                return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in {'min', 'max'} - params and len(node.args) >= 2
                        and not node.keywords and all(numeric(arg) for arg in node.args))

            expr = fn.body[0].value
            if selected == 0 and expr and scan_expression(expr, params):
                return 2, 'Independent reductions scan the input with bounded work per scalar item.'
            if (selected == 2 and expr and numeric(expr) and any(isinstance(n, ast.Sub) for n in ast.walk(expr))
                    and any(isinstance(n, ast.Call) for n in ast.walk(expr))):
                return 0, 'For bounded-width numeric inputs, this expression does a fixed number of arithmetic operations and scalar comparisons.'
    if selected == 0 or (selected == 2 and not classroom):
        return cost_evidence(tree, indexed_only=selected == 2)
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
