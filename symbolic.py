"""Compose a conditional upper bound for a small subset of Python functions."""

import ast
from collections import Counter

from structure import call_name, integer
from binary_search import binary_search_bound


class Unsupported(Exception):
    """The snippet falls outside the compositional analyzer's subset."""


UNIT = ((),)
BUILTINS = {'len', 'range', 'sorted', 'sum', 'min', 'max', 'abs'}


def maximum(*costs):
    terms = set().union(*map(set, costs))
    counters = {term: Counter(term) for term in terms}
    return tuple(sorted(term for term in terms if not any(
        term != other and counters[term] <= counters[other] for other in terms
    )))


def product(left, right):
    return maximum(tuple(tuple(sorted(a + b)) for a in left for b in right))


class Bound:
    def __init__(self, function, assumptions):
        arguments = function.args
        if function.decorator_list or arguments.vararg or arguments.kwarg or arguments.kwonlyargs or arguments.defaults:
            raise Unsupported
        self.parameters = {arg.arg: arg.annotation for arg in arguments.posonlyargs + arguments.args}
        if self.parameters.keys() & BUILTINS:
            raise Unsupported
        self.aliases = {}
        self.lengths = {}
        self.lists = {}
        self.loop_work = []
        self.nonnegative_indices = set()
        self.assumptions = {}
        self.fixed_lengths = assumptions.get('fixed_lengths', {})
        self.callback_costs = assumptions.get('callback_costs', {})
        self.used_assumptions = {}
        self.resolved_callbacks = []
        self.steps = []
        self.work = []
        self.sort_workspace = []
        self.temporary_storage = []
        self.returns = []
        self.space_supported = True
        self.read_names = set(self.parameters)
        self.body = function.body

    def term(self, kind, name):
        if name not in self.parameters:
            raise Unsupported
        self.assumptions.setdefault(name, kind)
        if self.assumptions[name] != kind:
            raise Unsupported
        if kind == 'sequence' and name in self.fixed_lengths:
            self.used_assumptions[name] = f'len({name}) = {self.fixed_lengths[name]}'
            return UNIT
        return (((name, False),),)

    def size(self, node, *, explicit_sequence=False):
        if isinstance(node, (ast.List, ast.Tuple)):
            return UNIT
        if not isinstance(node, ast.Name):
            raise Unsupported
        if node.id in self.aliases:
            return self.aliases[node.id]
        if node.id in self.lists:
            if self.loop_work:
                raise Unsupported
            return self.lists[node.id]
        if explicit_sequence and node.id not in self.fixed_lengths:
            annotation = self.parameters.get(node.id)
            annotation = annotation.value if isinstance(annotation, ast.Subscript) else annotation
            if call_name(annotation).lower() not in {'list', 'tuple'}:
                raise Unsupported
        return self.term('sequence', node.id)

    def loop_extent(self, iterable):
        if not isinstance(iterable, ast.Call):
            return self.size(iterable)
        if not isinstance(iterable.func, ast.Name) or iterable.func.id != 'range' or iterable.keywords or not 1 <= len(iterable.args) <= 3:
            raise Unsupported
        args = iterable.args
        if all(map(integer, args)):
            return UNIT
        if len(args) == 3 and (not integer(args[2]) or args[2].value <= 0):
            raise Unsupported
        if len(args) >= 2 and not (integer(args[0]) or self.index_start(args[0])):
            raise Unsupported
        stop = args[0] if len(args) == 1 else args[1]
        if isinstance(stop, ast.Name):
            if stop.id in self.lengths:
                return self.lengths[stop.id]
            return self.term('integer', stop.id)
        if isinstance(stop, ast.Call) and isinstance(stop.func, ast.Name) and stop.func.id == 'len' and len(stop.args) == 1 and not stop.keywords:
            return self.size(stop.args[0])
        raise Unsupported

    def index_start(self, node):
        if isinstance(node, ast.Name):
            return node.id in self.nonnegative_indices
        return (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
                and isinstance(node.left, ast.Name) and node.left.id in self.nonnegative_indices
                and integer(node.right) and node.right.value >= 0)

    def sorting_cost(self, extent, line):
        self.sort_workspace.append(extent)
        if extent == UNIT:
            return UNIT
        self.work.append((line, 'Storage', 'Temporary sorting workspace', extent))
        variables = {name for term in extent for name, _ in term}
        self.steps.append((line, 'Sorting scales with the number of elements in the collection times its logarithm.'))
        return product(extent, tuple(((name, True),) for name in variables))

    def callback(self, name, line):
        cost = self.callback_costs[name]
        self.resolved_callbacks.append((line, name))
        self.steps.append((line, f'Apply the supplied per-call cost of {name}.'))
        if cost == 'constant':
            self.used_assumptions[name] = f'{name} takes O(1) per call'
            return UNIT
        if cost == 'unknown':
            self.used_assumptions[name] = f'T({name}) denotes the worst-case cost of one call'
            return self.term('callback', name)
        self.used_assumptions[name] = f'{name} takes O(len({cost})) per call'
        return self.term('sequence', cost)

    def expression(self, node):
        if node is None or isinstance(node, ast.Constant):
            return UNIT
        if isinstance(node, ast.Name) and node.id in self.read_names:
            return UNIT
        if isinstance(node, (ast.List, ast.Tuple)):
            return maximum(UNIT, *(self.expression(item) for item in node.elts))
        if isinstance(node, ast.BinOp):
            if any(isinstance(operand, (ast.List, ast.Tuple))
                   or isinstance(operand, ast.Constant) and isinstance(operand.value, (str, bytes))
                   or isinstance(operand, ast.Name) and operand.id in self.lists.keys() | self.aliases.keys()
                   for operand in (node.left, node.right)):
                self.space_supported = False
        if isinstance(node, (ast.BinOp, ast.BoolOp, ast.UnaryOp, ast.IfExp)):
            return maximum(UNIT, *(self.expression(item) for item in ast.iter_child_nodes(node) if isinstance(item, ast.expr)))
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            self.size(node.value)
            return self.expression(node.slice)
        if isinstance(node, ast.Compare):
            parts = [self.expression(node.left)]
            for operator, operand in zip(node.ops, node.comparators):
                parts.append(self.expression(operand))
                if isinstance(operator, (ast.In, ast.NotIn)):
                    parts.append(self.size(operand, explicit_sequence=True))
                    self.steps.append((node.lineno, 'Sequence membership may scan its right-hand operand.'))
            return maximum(*parts)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in self.callback_costs:
            if any(isinstance(arg, ast.Starred) for arg in node.args) or any(kw.arg is None for kw in node.keywords):
                raise Unsupported
            arguments = [*node.args, *(kw.value for kw in node.keywords)]
            return maximum(self.callback(node.func.id, node.lineno),
                           *(self.expression(arg) for arg in arguments))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'count'
                and isinstance(node.func.value, ast.Name) and node.func.value.id in self.fixed_lengths
                and len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and not node.keywords):
            return self.size(node.func.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1:
            argument = node.args[0]
            name = node.func.id
            if (self.callback_costs and name in {'sum', 'min', 'max'} and not node.keywords
                    and isinstance(argument, ast.GeneratorExp) and len(argument.generators) == 1):
                clause = argument.generators[0]
                target = clause.target
                if clause.is_async or not isinstance(target, ast.Name) or target.id in self.parameters:
                    raise Unsupported
                extent = self.loop_extent(clause.iter)
                original = self.read_names.copy()
                self.read_names.add(target.id)
                cost = maximum(self.expression(argument.elt), *(self.expression(test) for test in clause.ifs))
                self.read_names = original
                return product(extent, cost)
            argument_cost = self.expression(argument)
            if name in {'len', 'abs'} and not node.keywords:
                return argument_cost
            if name in {'sum', 'min', 'max', 'sorted'}:
                extent = self.size(argument)
                if node.keywords:
                    key = node.keywords[0].value
                    if (name == 'sum' or len(node.keywords) != 1 or node.keywords[0].arg != 'key'
                            or not isinstance(key, ast.Name) or key.id not in self.callback_costs):
                        raise Unsupported
                    argument_cost = maximum(argument_cost, product(extent, self.callback(key.id, node.lineno)))
                if name == 'sorted':
                    self.temporary_storage.append((node, extent))
                    return maximum(argument_cost, self.sorting_cost(extent, node.lineno))
                return maximum(argument_cost, extent)
        raise Unsupported

    def sequence(self, body, depth=0):
        costs = []
        for node in body:
            cost = self.statement(node, depth)
            costs.append(cost)
            if not depth and cost != UNIT:
                value = getattr(node, 'value', None)
                if isinstance(value, ast.Call) and call_name(value.func) in {'sort', 'sorted'}:
                    detail = 'Sort the collection'
                else:
                    detail = ('Loop and its body' if isinstance(node, (ast.For, ast.While)) else
                              'Branch and its body' if isinstance(node, ast.If) else 'Evaluate statement')
                self.work.append((node.lineno, 'Time', detail, cost))
        return maximum(UNIT, *costs)

    def returned_storage(self, expression):
        if isinstance(expression, ast.Name):
            for collections in (self.lists, self.aliases):
                if expression.id in collections:
                    return collections[expression.id], {expression.id}
        if isinstance(expression, ast.Call):
            for node, extent in self.temporary_storage:
                if node is expression:
                    return extent, {node}
        if isinstance(expression, (ast.List, ast.Tuple, ast.IfExp, ast.BoolOp)):
            parts = (expression.elts if isinstance(expression, (ast.List, ast.Tuple)) else expression.values
                     if isinstance(expression, ast.BoolOp) else [expression.body, expression.orelse])
            storage = [self.returned_storage(part) for part in parts]
            return maximum(UNIT, *(extent for extent, _ in storage)), set().union(*(names for _, names in storage))
        return UNIT, set()

    def space(self):
        output = maximum(UNIT, *(extent for extent, _ in self.returns))
        # Only exclude an allocation from workspace if every exit returns it.
        returned = set.intersection(*(names for _, names in self.returns)) if (
            self.returns and isinstance(self.body[-1], ast.Return)) else set()
        temporary = [extent for node, extent in self.temporary_storage if node not in returned]
        auxiliary = maximum(UNIT, *self.sort_workspace, *temporary,
                            *(extent for name, extent in {**self.lists, **self.aliases}.items() if name not in returned))
        return output, auxiliary

    def pair_scene(self):
        # The scene uses its own numeric sample. Only offer it for the filtered
        # pair-sum structure so its illustrated values follow the analyzed code.
        loops = [node for node in self.body if isinstance(node, ast.For)]
        if len(loops) != 1 or len(loops[0].body) != 1 or not isinstance(loops[0].body[0], ast.For):
            return None
        outer = loops[0]
        inner = outer.body[0]
        if not (isinstance(outer.target, ast.Name) and isinstance(inner.target, ast.Name)
                and isinstance(outer.iter, ast.Call) and isinstance(inner.iter, ast.Call)
                and len(outer.iter.args) == 1 and len(inner.iter.args) == 2
                and len(inner.body) == 2 and isinstance(inner.body[0], ast.Assign)
                and isinstance(inner.body[1], ast.If)):
            return None
        total, condition = inner.body
        if not (len(total.targets) == 1 and isinstance(total.targets[0], ast.Name)
                and isinstance(total.value, ast.BinOp) and isinstance(total.value.op, ast.Add)
                and isinstance(total.value.left, ast.Subscript) and isinstance(total.value.left.value, ast.Name)
                and len(condition.body) == 1 and isinstance(condition.body[0], ast.Expr)
                and isinstance(condition.body[0].value, ast.Call)
                and isinstance(condition.body[0].value.func, ast.Attribute)
                and isinstance(condition.body[0].value.func.value, ast.Name)):
            return None
        values = total.value.left.value.id
        output = condition.body[0].value.func.value.id
        i, j, value = outer.target.id, inner.target.id, total.targets[0].id
        count = ast.unparse(outer.iter.args[0])
        expected = ast.parse(f"""for {i} in range({count}):
    for {j} in range({i} + 1, {count}):
        {value} = {values}[{i}] + {values}[{j}]
        if {value} % 2 == 0:
            {output}.append({value})
""").body[0]
        length = any(
            isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name) and node.targets[0].id == count
            and ast.dump(node.value) == ast.dump(ast.parse(f'len({values})', mode='eval').body)
            for node in self.body[:self.body.index(outer)]
        ) or count == f'len({values})'
        sort = next((node for node in self.body[self.body.index(outer) + 1:]
                     if isinstance(node, ast.Expr) and ast.unparse(node.value) == f'{output}.sort()'), None)
        if values not in self.parameters or not length or sort is None or ast.dump(outer) != ast.dump(expected):
            return None
        return {'pairs': inner.lineno, 'filter': condition.lineno,
                'growth': condition.body[0].lineno, 'sort': sort.lineno}

    def statement(self, node, depth):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            method = call.func
            if (not depth and not call.args and not call.keywords and isinstance(method, ast.Attribute)
                    and method.attr == 'sort' and isinstance(method.value, ast.Name)
                    and method.value.id in self.parameters.keys() | self.lists.keys() | self.aliases.keys()):
                return self.sorting_cost(self.size(method.value), node.lineno)
            if (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                    and method.value.id in self.lists and not call.keywords):
                name = method.value.id
                if method.attr == 'append' and len(call.args) == 1:
                    if any(isinstance(part, ast.Name) and part.id in self.lists.keys() | self.aliases.keys()
                           or isinstance(part, ast.Call) and call_name(part.func) == 'sorted'
                           for part in ast.walk(call.args[0])):
                        self.space_supported = False
                    cost = self.expression(call.args[0])
                    growth = UNIT
                    for extent in self.loop_work:
                        growth = product(growth, extent)
                    self.lists[name] = maximum(self.lists[name], growth)
                    self.work.append((node.lineno, 'Storage', f'Elements added to {name}', growth))
                    self.steps.append((node.lineno, f'Each visit appends at most one element to {name}.'))
                    return cost
                raise Unsupported
        if isinstance(node, ast.Return):
            cost = self.expression(node.value)
            self.returns.append(self.returned_storage(node.value))
            return cost
        if isinstance(node, ast.Expr):
            return self.expression(node.value)
        if isinstance(node, ast.Pass):
            return UNIT
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
            if (target in self.parameters or target in BUILTINS or target in self.lengths
                    or target in self.lists or target in self.nonnegative_indices):
                raise Unsupported
            cost = self.expression(node.value)
            if (not depth and target not in self.read_names and isinstance(node.value, ast.List)):
                # Keep elements scalar so built-in comparisons and appends have the assumed cost.
                if any(isinstance(item, (ast.List, ast.Tuple)) for item in node.value.elts):
                    raise Unsupported
                self.lists[target] = UNIT
            elif (not depth and target not in self.read_names and isinstance(node.value, ast.Call)
                  and isinstance(node.value.func, ast.Name) and node.value.func.id == 'len'):
                self.lengths[target] = self.size(node.value.args[0])
            elif isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'sorted':
                if depth or target in self.read_names:
                    raise Unsupported
                self.aliases[target] = self.size(node.value.args[0])
                self.temporary_storage = [(call, extent) for call, extent in self.temporary_storage if call is not node.value]
            elif isinstance(node.value, (ast.Name, ast.List, ast.Tuple)) and (
                isinstance(node.value, (ast.List, ast.Tuple))
                or node.value.id in self.aliases or node.value.id in self.parameters or node.value.id in self.lists
            ):
                # A simple assignment from an argument might be numeric. Tracking mutable aliases here
                # would require type inference, so let the learned branches handle this pattern.
                raise Unsupported
            elif target in self.aliases:
                raise Unsupported
            self.read_names.add(target)
            return cost
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if (node.target.id not in self.read_names or node.target.id in self.parameters
                    or node.target.id in self.aliases or node.target.id in self.lists or node.target.id in self.lengths
                    or node.target.id in self.nonnegative_indices):
                raise Unsupported
            return self.expression(node.value)
        if isinstance(node, ast.If):
            test = self.expression(node.test)
            original = self.read_names.copy()
            first = self.sequence(node.body, depth + 1)
            body_names = self.read_names
            self.read_names = original
            second = self.sequence(node.orelse, depth + 1)
            self.read_names &= body_names
            return maximum(test, first, second)
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and not node.orelse:
            target = node.target.id
            if (target in self.parameters or target in self.aliases or target in self.lengths
                    or target in self.lists or target in self.nonnegative_indices or target in BUILTINS):
                raise Unsupported
            if isinstance(node.iter, ast.Name) and node.iter.id in self.lists:
                raise Unsupported
            extent = self.loop_extent(node.iter)
            previous_names = self.read_names.copy()
            self.read_names.add(target)
            self.steps.append((node.lineno, 'Literal loop bound.' if extent == UNIT else 'Multiply work in the loop body by the iteration bound.'))
            previous_indices = self.nonnegative_indices.copy()
            if isinstance(node.iter, ast.Call):
                args = node.iter.args
                if len(args) == 1 or ((integer(args[0]) and args[0].value >= 0) or self.index_start(args[0])):
                    if len(args) < 3 or (integer(args[2]) and args[2].value > 0):
                        self.nonnegative_indices.add(target)
            self.loop_work.append(extent)
            cost = product(extent, self.sequence(node.body, depth + 1))
            self.loop_work.pop()
            self.nonnegative_indices = previous_indices
            self.read_names = previous_names
            if isinstance(node.iter, (ast.List, ast.Tuple)):
                cost = maximum(cost, self.expression(node.iter))
            return cost
        if isinstance(node, ast.While) and isinstance(node.test, ast.Compare) and not node.orelse:
            test = node.test
            if (not isinstance(test.left, ast.Name) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Gt)
                    or not integer(test.comparators[0]) or test.comparators[0].value < 1):
                raise Unsupported
            variable = test.left.id
            updates = [item for item in node.body if isinstance(item, ast.AugAssign) and isinstance(item.target, ast.Name)
                       and item.target.id == variable and isinstance(item.op, ast.FloorDiv) and integer(item.value) and item.value.value >= 2]
            if len(updates) != 1:
                raise Unsupported
            self.term('integer', variable)
            self.steps.append((node.lineno, 'Floor division by a constant gives logarithmically many iterations.'))
            other_statements = [item for item in node.body if item is not updates[0]]
            previous_names = self.read_names.copy()
            extent = (((variable, True),),)
            self.loop_work.append(extent)
            cost = product(extent, self.sequence(other_statements, depth + 1))
            self.loop_work.pop()
            self.read_names = previous_names
            return cost
        raise Unsupported


def estimate(tree: ast.Module, assumptions=None) -> dict | None:
    body = [node for node in tree.body if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant)]
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef):
        return None
    search = binary_search_bound(body[0], assumptions or {})
    if search:
        return search
    try:
        analysis = Bound(body[0], assumptions or {})
        cost = analysis.sequence(analysis.body)
    except (Unsupported, RecursionError):
        return None
    storage = analysis.space() if analysis.space_supported and not analysis.resolved_callbacks else None
    named = {name for bound in (cost, *(storage or ()), *(row[3] for row in analysis.work))
             for term in bound for name, _ in term}
    ordinary = [name for name in analysis.parameters if name in named and analysis.assumptions[name] != 'callback']
    if len(ordinary) > 4:
        return None
    symbols = dict(zip(ordinary, 'nmqk'))
    symbols.update({name: f'T({name})' for name in analysis.parameters if name in named and name not in symbols})
    def render(bound):
        rendered = []
        for term in bound:
            factors = Counter(term)
            parts = []
            for (name, logarithm), power in sorted(factors.items(), key=lambda item: (list(symbols).index(item[0][0]), item[0][1])):
                symbol = symbols[name]
                factor = 'log ' + symbol if logarithm else symbol
                if power > 1:
                    factor = ('(' + factor + ')' if logarithm else factor) + {2: '²', 3: '³'}.get(power, '^' + str(power))
                parts.append(factor)
            rendered.append(' · '.join(parts) or '1')
        return 'O(' + ' + '.join(rendered) + ')'
    conditions = 'Assumes ordinary built-in sequences, positive integer loop bounds where used, and unit-cost scalar operations.'
    if analysis.resolved_callbacks:
        conditions += ' Callbacks leave the sizes of traversed collections and loop bounds unchanged.'
    return {'bound': render(cost),
            'pair_scene': analysis.pair_scene(),
            'work': [{'line': line, 'kind': kind, 'detail': detail, 'bound': render(bound)}
                     for line, kind, detail, bound in sorted(analysis.work)],
            'space': {'output': render(storage[0]), 'auxiliary': render(storage[1]),
                      'conditions': 'Counts newly allocated output and peak working space separately. '
                                    'Excludes input storage and assumes fixed-size scalar values. '
                                    'Python list sorting can allocate temporary storage proportional to the list length.'}
                     if storage else None,
            'inputs': {symbol: ('len(' + name + ')' if analysis.assumptions[name] == 'sequence'
                               else 'worst-case cost per call' if analysis.assumptions[name] == 'callback' else name)
                       for name, symbol in symbols.items()},
            'assumptions': list(analysis.used_assumptions.values()),
            'resolved_callbacks': analysis.resolved_callbacks,
            'steps': [{'line': line, 'detail': detail} for line, detail in sorted(set(analysis.steps))],
            'conditions': conditions + ' The bound covers the recognized control flow.'}
