"""Compose a conditional upper bound for a small subset of Python functions."""

import ast
from collections import Counter

from structure import call_name, integer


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
    def __init__(self, function):
        arguments = function.args
        if function.decorator_list or arguments.vararg or arguments.kwarg or arguments.kwonlyargs or arguments.defaults:
            raise Unsupported
        self.parameters = {arg.arg: arg.annotation for arg in arguments.posonlyargs + arguments.args}
        if self.parameters.keys() & BUILTINS:
            raise Unsupported
        self.aliases = {}
        self.assumptions = {}
        self.steps = []
        self.read_names = set(self.parameters)
        self.body = function.body

    def term(self, kind, name):
        if name not in self.parameters:
            raise Unsupported
        self.assumptions.setdefault(name, kind)
        if self.assumptions[name] != kind:
            raise Unsupported
        return (((name, False),),)

    def size(self, node, *, explicit_sequence=False):
        if isinstance(node, (ast.List, ast.Tuple)):
            return UNIT
        if not isinstance(node, ast.Name):
            raise Unsupported
        if node.id in self.aliases:
            return self.aliases[node.id]
        if explicit_sequence:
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
        if len(args) >= 2 and not integer(args[0]):
            raise Unsupported
        stop = args[0] if len(args) == 1 else args[1]
        if isinstance(stop, ast.Name):
            return self.term('integer', stop.id)
        if isinstance(stop, ast.Call) and isinstance(stop.func, ast.Name) and stop.func.id == 'len' and len(stop.args) == 1 and not stop.keywords:
            return self.size(stop.args[0])
        raise Unsupported

    def expression(self, node):
        if node is None or isinstance(node, ast.Constant):
            return UNIT
        if isinstance(node, ast.Name) and node.id in self.read_names:
            return UNIT
        if isinstance(node, (ast.List, ast.Tuple)):
            return maximum(UNIT, *(self.expression(item) for item in node.elts))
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
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords and len(node.args) == 1:
            argument = node.args[0]
            name = node.func.id
            argument_cost = self.expression(argument)
            if name in {'len', 'abs'}:
                return argument_cost
            if name in {'sum', 'min', 'max', 'sorted'}:
                extent = self.size(argument)
                if name == 'sorted' and extent != UNIT:
                    variables = [variable for term in extent for variable, _ in term]
                    self.steps.append((node.lineno, 'Sorting can add an input-size times logarithm term.'))
                    return maximum(argument_cost, product(extent, tuple(((variable, True),) for variable in variables)))
                return maximum(argument_cost, extent)
        raise Unsupported

    def sequence(self, body, depth=0):
        return maximum(UNIT, *(self.statement(node, depth) for node in body))

    def statement(self, node, depth):
        if isinstance(node, (ast.Return, ast.Expr)):
            return self.expression(node.value)
        if isinstance(node, ast.Pass):
            return UNIT
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
            if target in self.parameters or target in BUILTINS:
                raise Unsupported
            cost = self.expression(node.value)
            if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'sorted':
                if depth or target in self.read_names:
                    raise Unsupported
                self.aliases[target] = self.size(node.value.args[0])
            elif isinstance(node.value, (ast.Name, ast.List, ast.Tuple)) and (
                isinstance(node.value, (ast.List, ast.Tuple))
                or node.value.id in self.aliases or node.value.id in self.parameters
            ):
                # A simple assignment from an argument might be numeric. Tracking mutable aliases here
                # would require type inference, so let the learned branches handle this pattern.
                raise Unsupported
            elif target in self.aliases:
                raise Unsupported
            self.read_names.add(target)
            return cost
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if node.target.id not in self.read_names or node.target.id in self.parameters or node.target.id in self.aliases:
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
            if target in self.parameters or target in self.aliases or target in BUILTINS:
                raise Unsupported
            extent = self.loop_extent(node.iter)
            previous_names = self.read_names.copy()
            self.read_names.add(target)
            self.steps.append((node.lineno, 'Literal loop bound.' if extent == UNIT else 'Multiply work in the loop body by the iteration bound.'))
            cost = product(extent, self.sequence(node.body, depth + 1))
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
            cost = product((((variable, True),),), self.sequence(other_statements, depth + 1))
            self.read_names = previous_names
            return cost
        raise Unsupported


def estimate(tree: ast.Module) -> dict | None:
    body = [node for node in tree.body if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant)]
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef):
        return None
    try:
        analysis = Bound(body[0])
        cost = analysis.sequence(analysis.body)
    except (Unsupported, RecursionError):
        return None
    named = {name for term in cost for name, _ in term}
    if len(named) > 4:
        return None
    symbols = {name: symbol for name, symbol in zip((arg for arg in analysis.parameters if arg in named), 'nmqk')}
    rendered = []
    for term in cost:
        factors = Counter(term)
        parts = []
        for (name, logarithm), power in sorted(factors.items(), key=lambda item: (list(symbols).index(item[0][0]), item[0][1])):
            symbol = symbols[name]
            factor = 'log ' + symbol if logarithm else symbol
            if power > 1:
                factor = ('(' + factor + ')' if logarithm else factor) + {2: '²', 3: '³'}.get(power, '^' + str(power))
            parts.append(factor)
        rendered.append(' · '.join(parts) or '1')
    return {'bound': 'O(' + ' + '.join(rendered) + ')',
            'inputs': {symbol: ('len(' + name + ')' if analysis.assumptions[name] == 'sequence' else name)
                       for name, symbol in symbols.items()},
            'steps': [{'line': line, 'detail': detail} for line, detail in sorted(set(analysis.steps))],
            'conditions': 'Assumes ordinary built-in sequences, positive integer loop bounds where used, and unit-cost scalar operations. The bound covers the recognized control flow.'}
