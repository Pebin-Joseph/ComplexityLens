"""Static Python features and independently reported optimization opportunities."""

import ast
import math
from collections import Counter

SCHEMA = 'ast-v1'
FEATURES = (
    'nodes', 'functions', 'for loops', 'while loops', 'loop depth', 'growing loop depth',
    'fixed loops', 'log updates', 'branches', 'comprehensions', 'generator clauses',
    'recursive functions', 'self calls', 'branching recursion', 'sorts', 'membership tests',
    'list membership', 'hash membership', 'slices', 'collections', 'calls', 'local calls',
    'range calls', 'arithmetic operations', 'modulo operations', 'bitwise operations',
    'comparisons', 'subscripting', 'assignments', 'returns', 'imports', 'heap operations',
    'queue scans', 'bulk operations', 'breaks', 'try blocks', 'nested sorts',
    'recursive caching', 'nested membership', 'nested bulk operations', 'loop calls',
    'numeric literals', 'early returns', 'loop depth 2+', 'list comprehensions',
)

LOOPS = (ast.For, ast.AsyncFor, ast.While)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def call_name(node):
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ''


def integer(node):
    return isinstance(node, ast.Constant) and type(node.value) is int


def fixed_loop(node):
    if isinstance(node, ast.While):
        return False
    iterable = node.iter
    return isinstance(iterable, (ast.List, ast.Tuple, ast.Set)) or (
        isinstance(iterable, ast.Call) and call_name(iterable) == 'range'
        and 1 <= len(iterable.args) <= 3 and all(map(integer, iterable.args))
    )


def geometric_update(node):
    variables = {part.id for part in ast.walk(node.test) if isinstance(part, ast.Name)}
    for child in node.body:
        if (isinstance(child, ast.AugAssign) and isinstance(child.target, ast.Name)
                and child.target.id in variables and isinstance(child.op, (ast.FloorDiv, ast.Mult, ast.RShift, ast.LShift))
                and integer(child.value) and child.value.value >= (1 if isinstance(child.op, (ast.RShift, ast.LShift)) else 2)):
            return child
    return None


def collection_type(node):
    if isinstance(node, (ast.List, ast.ListComp, ast.Tuple)) or isinstance(node, ast.Call) and call_name(node) in {'list', 'tuple', 'sorted'}:
        return 'sequence'
    if isinstance(node, (ast.Dict, ast.DictComp, ast.Set, ast.SetComp)) or isinstance(node, ast.Call) and call_name(node) in {'set', 'dict', 'frozenset'}:
        return 'hash'
    return ''


class Inspector(ast.NodeVisitor):
    def __init__(self, tree):
        self.counts = Counter()
        self.evidence = []
        self.findings = []
        self.loops = []
        self.function = None
        self.bindings = {}
        self.definitions = {node.name for node in ast.walk(tree) if isinstance(node, FUNCTIONS)}

    def record(self, node, title, detail, kind='Structure'):
        self.evidence.append({'line': node.lineno, 'end': getattr(node, 'end_lineno', node.lineno),
                              'title': title, 'detail': detail, 'kind': kind})

    def find(self, node, title, before, after, action, condition, tradeoff):
        self.findings.append(dict(line=node.lineno, title=title, before=before, after=after,
                                  action=action, condition=condition, tradeoff=tradeoff))

    def visit_FunctionDef(self, node):
        self.counts['functions'] += 1
        previous = self.function, self.loops, self.bindings
        self.function, self.loops, self.bindings = node.name, [], {}
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        for arg in args:
            annotation = arg.annotation
            if isinstance(annotation, ast.Subscript):
                annotation = annotation.value
            kind = call_name(annotation).lower()
            if kind in {'list', 'tuple', 'set', 'dict', 'frozenset'}:
                self.bindings[arg.arg] = 'sequence' if kind in {'list', 'tuple'} else 'hash'
        own_calls = []
        stack = list(node.body)
        while stack:
            child = stack.pop()
            if isinstance(child, (*FUNCTIONS, ast.Lambda, ast.ClassDef)):
                continue
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == node.name:
                own_calls.append(child)
            stack.extend(ast.iter_child_nodes(child))
        if own_calls:
            self.counts['recursive functions'] += 1
            self.counts['self calls'] += len(own_calls)
            self.counts['branching recursion'] += int(len(own_calls) > 1)
            self.counts['recursive caching'] += int(any(call_name(d) in {'cache', 'lru_cache'} for d in node.decorator_list))
            for call in own_calls:
                self.record(call, 'Direct recursive call', f'Calls {node.name} from within its own body. Check the base case and how its arguments shrink.', 'Recursion')
            self.memoization(node)
        self.generic_visit(node)
        self.function, self.loops, self.bindings = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def memoization(self, node):
        # Narrow match for the familiar Fibonacci recurrence, including its base case.
        if node.decorator_list or len(node.args.args) != 1 or len(node.body) != 2:
            return
        variable = node.args.args[0].arg
        base, result = node.body
        if not isinstance(base, ast.If) or base.orelse or len(base.body) != 1 or not isinstance(base.body[0], ast.Return):
            return
        test = base.test
        base_value = base.body[0].value
        if not (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == variable
                and len(test.ops) == 1 and isinstance(test.ops[0], ast.Lt) and integer(test.comparators[0])
                and test.comparators[0].value == 2 and isinstance(base_value, ast.Name) and base_value.id == variable):
            return
        expression = result.value if isinstance(result, ast.Return) else None
        if not (isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Add)):
            return
        steps = []
        for call in (expression.left, expression.right):
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == node.name
                    and len(call.args) == 1 and not call.keywords):
                return
            arg = call.args[0]
            if not (isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Sub) and isinstance(arg.left, ast.Name)
                    and arg.left.id == variable and integer(arg.right)):
                return
            steps.append(arg.right.value)
        if sorted(steps) == [1, 2]:
            self.find(result, 'Cache overlapping recursive states', 'Exponential calls', 'O(n) states',
                      'Cache results for each input, or use iterative dynamic programming.',
                      'Assume a nonnegative integer input and deterministic recursion. Counts treat integer arithmetic as unit cost.',
                      'Memoization uses O(n) cache and stack space. Iteration can use two growing integer values.')

    def visit_For(self, node):
        fixed = fixed_loop(node)
        is_while = isinstance(node, ast.While)
        self.counts['while loops' if is_while else 'for loops'] += 1
        self.counts['fixed loops'] += int(fixed)
        update = geometric_update(node) if is_while else None
        self.counts['log updates'] += int(update is not None)
        earlier_bindings = self.bindings.copy()
        self.visit(node.test if is_while else node.iter)
        self.loops.append((node, fixed))
        depth = len(self.loops)
        self.counts['loop depth'] = max(self.counts['loop depth'], depth)
        self.counts['loop depth 2+'] += int(depth >= 2)
        self.counts['growing loop depth'] = max(self.counts['growing loop depth'], sum(not f for _, f in self.loops))
        self.record(node, 'Fixed-bound loop' if fixed else ('While loop' if is_while else 'Input-dependent loop'),
                    f'Loop depth {depth}. ' + ('The iterable has a literal, input-independent size.' if fixed else
                    'The trip count depends on the iterable or the termination condition.'), 'Control flow')
        if update is not None:
            self.record(update, 'Geometric loop update', 'A condition variable changes geometrically. A logarithmic trip count depends on its initial value and termination condition.', 'Control flow')
        if not is_while:
            for item in ast.walk(node.target):
                if isinstance(item, ast.Name):
                    self.bindings.pop(item.id, None)
        for statement in node.body:
            self.visit(statement)
        self.loops.pop()
        self.bindings = {key: value for key, value in earlier_bindings.items() if self.bindings.get(key) == value}
        for statement in node.orelse:
            self.visit(statement)

    visit_AsyncFor = visit_For
    visit_While = visit_For

    def visit_Assign(self, node):
        self.counts['assignments'] += 1
        self.visit(node.value)
        for target in node.targets:
            self.visit(target)
            if isinstance(target, ast.Name):
                self.bindings[target.id] = collection_type(node.value)

    def visit_AnnAssign(self, node):
        self.counts['assignments'] += 1
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            self.bindings[node.target.id] = collection_type(node.value)

    def visit_If(self, node):
        self.counts['branches'] += 1
        self.visit(node.test)
        original = self.bindings.copy()
        for statement in node.body:
            self.visit(statement)
        body = self.bindings
        self.bindings = original
        for statement in node.orelse:
            self.visit(statement)
        self.bindings = {key: value for key, value in self.bindings.items() if body.get(key) == value}

    def visit_Compare(self, node):
        self.counts['comparisons'] += len(node.ops)
        for operator, value in zip(node.ops, node.comparators):
            if not isinstance(operator, (ast.In, ast.NotIn)):
                continue
            self.counts['membership tests'] += 1
            kind = self.bindings.get(value.id, '') if isinstance(value, ast.Name) else collection_type(value)
            self.counts['list membership'] += int(kind == 'sequence')
            self.counts['hash membership'] += int(kind == 'hash')
            self.counts['nested membership'] += int(bool(self.loops))
            label = {'sequence': 'Sequence membership', 'hash': 'Hash membership'}.get(kind, 'Membership test')
            self.record(node, label, 'Cost depends on the right-hand operand and element comparison.', 'Collection')
            if kind == 'sequence' and isinstance(value, ast.Name) and self.stable_in_loop(value.id):
                self.find(node, 'Index repeated membership lookups', 'O(q · m)', 'O(m + q) average',
                          f'Build a set from {value.id} once before the loop, then probe the set.',
                          'The sequence stays unchanged across queries. Elements and queries must be hashable, and set equality must match the intended lookup semantics.',
                          'Uses O(m) additional space. Here m is sequence length and q is query count.')
        self.generic_visit(node)

    def stable_in_loop(self, name):
        if not self.loops or all(fixed for _, fixed in self.loops):
            return False
        outer = self.loops[0][0]
        for part in ast.walk(outer):
            if isinstance(part, ast.Name) and part.id == name and isinstance(part.ctx, (ast.Store, ast.Del)):
                return False
            if isinstance(part, ast.Subscript) and call_name(part.value) == name and isinstance(part.ctx, (ast.Store, ast.Del)):
                return False
            if isinstance(part, ast.Call) and isinstance(part.func, ast.Attribute) and call_name(part.func.value) == name:
                return False
            if isinstance(part, ast.Call) and call_name(part) not in {'sorted', 'sum', 'len', 'range', 'enumerate', 'zip'}:
                arguments = [*part.args, *(keyword.value for keyword in part.keywords)]
                if any(isinstance(item, ast.Name) and item.id == name for item in arguments):
                    return False
        return True

    def visit_Call(self, node):
        name = call_name(node)
        self.counts['calls'] += 1
        self.counts['loop calls'] += int(bool(self.loops))
        self.counts['local calls'] += int(isinstance(node.func, ast.Name) and name in self.definitions)
        self.counts['range calls'] += int(name == 'range')
        self.counts['heap operations'] += int(name in {'heappop', 'heappush', 'heapify', 'heappushpop', 'heapreplace'})
        self.counts['collections'] += int(name in {'set', 'list', 'dict', 'tuple', 'deque'})
        if name in {'sorted', 'sort'}:
            self.counts['sorts'] += 1
            self.counts['nested sorts'] += int(bool(self.loops))
            self.record(node, 'Sorting call', 'Python sorting has O(m log m) worst-case comparison count for m elements.', 'Collection')
            if (isinstance(node.func, ast.Name) and name == 'sorted' and len(node.args) == 1 and not node.keywords
                    and isinstance(node.args[0], ast.Name) and self.bindings.get(node.args[0].id) == 'sequence'
                    and self.stable_in_loop(node.args[0].id)):
                self.find(node, 'Reuse a stable sorted view', 'O(q · m log m)', 'O(m log m) to sort once',
                          'Compute the sorted result before the loop and reuse it for each iteration.',
                          'The input order and contents stay fixed, comparisons are deterministic, and iterations do not mutate or require distinct sorted lists.',
                          'The sorted list stays allocated for the loop. Work using the list still counts separately.')
        if name in {'min', 'max', 'sum', 'any', 'all', 'join', 'count', 'index', 'reversed'}:
            self.counts['bulk operations'] += 1
            self.counts['nested bulk operations'] += int(bool(self.loops))
        if (name == 'sum' and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords
                and isinstance(node.args[0], ast.Subscript) and isinstance(node.args[0].slice, ast.Slice)
                and node.args[0].slice.step is None and isinstance(node.args[0].value, ast.Name)
                and self.bindings.get(node.args[0].value.id) == 'sequence' and self.stable_in_loop(node.args[0].value.id)):
            self.find(node, 'Precompute prefix sums', 'O(q · m) worst case', 'O(m + q)',
                      'Precompute prefix totals once and answer each range by subtracting two totals.',
                      'Use a static numeric sequence and contiguous ranges. Normalize negative and out-of-range slice indices and preserve empty slices.',
                      'Uses O(m) extra memory. Floating-point rounding can differ.')
        if (name == 'pop' and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                and len(node.args) == 1 and integer(node.args[0]) and node.args[0].value == 0
                and self.bindings.get(node.func.value.id) == 'sequence'):
            self.counts['queue scans'] += 1
            self.record(node, 'Front removal', 'List pop(0) shifts the remaining elements.', 'Collection')
            if self.loops:
                self.find(node, 'Use a deque for FIFO removal', 'O(m) per front pop', 'O(1) per popleft',
                          'Build a collections.deque and use popleft() for front removal.',
                          'The value acts as a FIFO queue and does not rely on list slicing, indexing or alias-visible list mutations.',
                          'Converting an existing list takes O(m) time and storage.')
        self.generic_visit(node)

    def visit_Subscript(self, node):
        self.counts['subscripting'] += 1
        if isinstance(node.slice, ast.Slice):
            self.counts['slices'] += 1
            self.record(node, 'Slice operation', 'Slicing a built-in list creates a new list proportional to the slice length.', 'Collection')
        self.generic_visit(node)

    def visit_comprehension_expression(self, node):
        self.counts['comprehensions'] += 1
        self.counts['generator clauses'] += len(node.generators)
        self.counts['list comprehensions'] += int(isinstance(node, ast.ListComp))
        self.record(node, 'Comprehension', f'{len(node.generators)} iteration clause(s). Each clause contributes iteration work.', 'Control flow')
        self.generic_visit(node)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_comprehension_expression


def extract(tree: ast.AST, explain: bool = True) -> tuple[list[float], dict]:
    inspector = Inspector(tree)
    inspector.visit(tree)
    counts = inspector.counts
    for node in ast.walk(tree):
        counts['nodes'] += 1
        counts['collections'] += int(isinstance(node, (ast.List, ast.Dict, ast.Set, ast.Tuple)))
        counts['branches'] += int(isinstance(node, (ast.IfExp, ast.Match, ast.ExceptHandler)))
        counts['numeric literals'] += int(isinstance(node, ast.Constant) and type(node.value) in (int, float, complex))
        counts['imports'] += int(isinstance(node, (ast.Import, ast.ImportFrom)))
        counts['returns'] += int(isinstance(node, ast.Return))
        counts['breaks'] += int(isinstance(node, (ast.Break, ast.Continue)))
        counts['try blocks'] += int(isinstance(node, (ast.Try, ast.TryStar)))
        counts['early returns'] += int(isinstance(node, ast.If) and any(isinstance(part, ast.Return) for part in node.body))
        if isinstance(node, (ast.BinOp, ast.AugAssign)):
            counts['arithmetic operations'] += 1
            counts['modulo operations'] += int(isinstance(node.op, ast.Mod))
            counts['bitwise operations'] += int(isinstance(node.op, (ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift)))
    vector = [math.log1p(counts[key]) for key in FEATURES]
    details = {}
    if explain:
        details = {'features': {key: counts[key] for key in FEATURES},
                   'evidence': sorted(inspector.evidence, key=lambda item: item['line'])[:120],
                   'findings': sorted(inspector.findings, key=lambda item: item['line'])[:30]}
    return vector, details
