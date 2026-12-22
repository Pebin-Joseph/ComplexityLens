"""Flag structural reasons a learned complexity class needs review."""

import ast
from collections import Counter


def arguments(args):
    return {arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs,
                                args.vararg, args.kwarg) if arg}


class Review(ast.NodeVisitor):
    def __init__(self):
        self.issues = {}
        self.scope = {}
        self.parameters = set()
        self.loops = []
        self.rebound = set()

    def record(self, kind, node, detail, parameter=None):
        self.issues[kind, node.lineno, parameter] = dict(kind=kind, line=node.lineno, detail=detail,
                                                       parameter=parameter)

    def resolve(self, node):
        if isinstance(node, ast.Name):
            name = node.id
            seen = set()
            while name in self.scope and name not in seen:
                target, line = self.scope[name]
                if line >= node.lineno:
                    break
                seen.add(name)
                name = target
            return name
        return None

    def block(self, body, params):
        previous = self.scope, self.parameters, self.loops, self.rebound
        # Only use aliases with one unconditional binding in this lexical scope.
        bindings = Bindings()
        for statement in body:
            bindings.visit(statement)
        self.parameters = params - bindings.names.keys()
        self.rebound = {name for name, count in bindings.names.items() if count > 1 or name in params}
        self.scope = {
            statement.targets[0].id: (statement.value.id, statement.lineno)
            for statement in body
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name) and isinstance(statement.value, ast.Name)
            and bindings.names[statement.targets[0].id] == 1
            and statement.targets[0].id not in params
            and bindings.names[statement.value.id] <= 1
            and (statement.value.id not in params or statement.value.id in self.parameters)
        }
        self.loops = []
        for statement in body:
            self.visit(statement)
        self.scope, self.parameters, self.loops, self.rebound = previous

    def visit_FunctionDef(self, node):
        self.block(node.body, arguments(node.args))

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.block(node.body, set())

    def visit_Lambda(self, node):
        previous = self.scope, self.parameters, self.loops, self.rebound
        self.scope, self.parameters, self.loops, self.rebound = {}, arguments(node.args), [], set()
        self.visit(node.body)
        self.scope, self.parameters, self.loops, self.rebound = previous

    def visit_ListComp(self, node):
        previous = self.scope, self.parameters, self.loops
        for clause in node.generators:
            self.visit(clause.iter)
            names = {item.id for item in ast.walk(clause.target) if isinstance(item, ast.Name)}
            self.parameters = self.parameters - names
            self.scope = {name: value for name, value in self.scope.items() if name not in names}
            self.loops = [name for name in self.loops if name not in names]
            for condition in clause.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.scope, self.parameters, self.loops = previous

    visit_DictComp = visit_SetComp = visit_GeneratorExp = visit_ListComp

    def visit_For(self, node):
        self.visit(node.iter)
        iterable = node.iter
        if (isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Name)
                and iterable.func.id in {'iter', 'enumerate'} and iterable.args):
            iterable = iterable.args[0]
        self.loops.append(self.resolve(iterable))
        for statement in node.body:
            self.visit(statement)
        self.loops.pop()
        for statement in node.orelse:
            self.visit(statement)

    def mutation(self, node, target):
        name = self.resolve(target)
        if name is not None and name in self.loops and name not in self.rebound:
            self.record('iteration_mutation', node,
                        f'This loop adds to {name} while iterating over it. A list iterator can visit '
                        'the new items, so the original length does not establish a time bound.')

    def visit_Call(self, node):
        callback = self.resolve(node.func)
        if isinstance(node.func, ast.Attribute):
            if node.func.attr in {'append', 'extend', 'insert'}:
                self.mutation(node, node.func.value)
            operation = node.func.attr
        else:
            operation = callback
        candidates = [callback]
        if operation in {'map', 'filter'} and node.args:
            candidates.append(self.resolve(node.args[0]))
        if operation in {'sorted', 'sort', 'min', 'max'}:
            candidates.extend(self.resolve(keyword.value) for keyword in node.keywords if keyword.arg == 'key')
        for name in candidates:
            if name in self.parameters:
                self.record('unknown_callback', node,
                            f'The caller supplies {name}. Its running time depends on the function passed in.', name)
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        if isinstance(node.op, ast.Add):
            self.mutation(node, node.target)
        self.generic_visit(node)


class Bindings(ast.NodeVisitor):
    def __init__(self):
        self.names = Counter()

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names[node.id] += 1

    def visit_FunctionDef(self, node):
        self.names[node.name] += 1

    def visit_AugAssign(self, node):
        # List += extends in place, so it does not create a new list identity.
        if not isinstance(node.op, ast.Add):
            self.visit(node.target)
        self.visit(node.value)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass


def review_reasons(tree):
    analysis = Review()
    analysis.block(tree.body, set())
    return sorted(analysis.issues.values(), key=lambda issue: issue['line'])
