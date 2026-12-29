"""Compare two readings of one rule text with the solver Z3. It runs in the container of studies/g13: one JSON job in each line, one JSON result out.

A reading is a Python function of whole numbers and truth values. It never runs. This file turns it into one formula, so Z3 can say for all cases at one time
if two readings are the same, and if not, it gives a case where they differ.
"""
import ast
import json
import operator
import sys

LIMIT = 5000  # The milliseconds of one question to Z3.
COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}


class Unclear(Exception):
    """The reading uses something that has no place in a rule: a loop, a call, a missing result."""


class Reader:
    """Turns one function into a formula. fields: {name: [lowest, highest]}, or {name: 'yes or no'}."""

    def __init__(self, z3, cells):
        self.z3, self.cells, self.unset = z3, cells, []

    def empty(self, like):
        """The value of a name or a result that this way through the function does not set. `read` checks later that it never counts."""
        self.unset.append((self.z3.FreshBool if like is not None and self.z3.is_bool(like) else self.z3.FreshInt)('unset'))
        return self.unset[-1]

    def number(self, term):
        if isinstance(term, list):
            raise Unclear('a list as a number')
        return self.z3.If(term, self.z3.IntVal(1), self.z3.IntVal(0)) if self.z3.is_bool(term) else term

    def truth(self, term):
        if isinstance(term, list):
            raise Unclear('a list as a truth value')
        return term if self.z3.is_bool(term) else term != 0

    def pick(self, test, yes, no):
        if isinstance(yes, list) or isinstance(no, list):
            raise Unclear('a list that depends on a condition')
        if self.z3.is_bool(yes) != self.z3.is_bool(no):
            yes, no = self.number(yes), self.number(no)
        return self.z3.If(self.truth(test), yes, no)

    def value(self, node, env):
        """The formula of an expression."""
        z3 = self.z3
        match node:
            case ast.Constant(value=bool() as fixed):
                return z3.BoolVal(fixed)
            case ast.Constant(value=int() as fixed):
                return z3.IntVal(fixed)
            case ast.Name(id=name) if name in env:
                return env[name]
            case ast.List(elts=parts) | ast.Tuple(elts=parts):  # Only for sum, min, max and count.
                return [self.value(part, env) for part in parts]
            case ast.BoolOp(op=op, values=values):
                terms = [self.value(part, env) for part in values]
                if not all(map(z3.is_bool, terms)):  # Python gives back the number here, and not a truth value.
                    raise Unclear('and / or with a number')
                return (z3.And if isinstance(op, ast.And) else z3.Or)(terms)
            case ast.UnaryOp(op=ast.Not(), operand=inner):
                return z3.Not(self.truth(self.value(inner, env)))
            case ast.UnaryOp(op=ast.USub(), operand=inner):
                return -self.number(self.value(inner, env))
            case ast.IfExp(test=test, body=yes, orelse=no):
                return self.pick(self.value(test, env), self.value(yes, env), self.value(no, env))
            case ast.Compare(left=left, ops=ops, comparators=others) if all(type(op) in COMPARE or isinstance(op, (ast.Is, ast.IsNot)) for op in ops):
                terms = [self.number(self.value(part, env)) for part in [left, *others]]
                signs = [operator.eq if isinstance(op, ast.Is) else operator.ne if isinstance(op, ast.IsNot) else COMPARE[type(op)] for op in ops]
                return z3.And([sign(a, b) for sign, a, b in zip(signs, terms, terms[1:], strict=False)])
            case ast.BinOp(left=left, op=ast.Add() | ast.Sub() | ast.Mult() as op, right=right):
                a, b = self.number(self.value(left, env)), self.number(self.value(right, env))
                return a + b if isinstance(op, ast.Add) else a - b if isinstance(op, ast.Sub) else a * b
            case ast.BinOp(left=left, op=ast.FloorDiv() | ast.Mod() as op, right=ast.Constant(value=int() as fixed)) if fixed > 0:
                a = self.number(self.value(left, env))
                return a / fixed if isinstance(op, ast.FloorDiv) else a % fixed
            case ast.Call(func=ast.Name(id='int' | 'bool' as name), args=[inner], keywords=[]):
                term = self.value(inner, env)
                return self.number(term) if name == 'int' else self.truth(term)
            case ast.Call(func=ast.Attribute(value=inner, attr='count'), args=[ast.Constant(value=True)], keywords=[]) if isinstance(found := self.value(inner, env), list) and found:
                return z3.Sum([self.number(term) for term in found])
            case ast.Call(func=ast.Name(id='sum'), args=[ast.GeneratorExp(elt=ast.Constant(value=1), generators=[ast.comprehension(target=ast.Name(id=one), iter=inner, ifs=[ast.Name(id=same)])])]) if (
                    one == same and isinstance(found := self.value(inner, env), list) and found):
                return z3.Sum([self.number(self.truth(term)) for term in found])
            case ast.Call(func=ast.Name(id='min' | 'max' | 'sum' as name), args=args, keywords=[]) if args:
                found = [self.value(part, env) for part in args]
                parts = found[0] if len(found) == 1 and isinstance(found[0], list) else found if name != 'sum' and len(found) > 1 else []
                terms = [self.number(term) for term in parts]
                if terms and name == 'sum':
                    return z3.Sum(terms)
                if terms:
                    found = terms[0]
                    for term in terms[1:]:
                        found = z3.If(term < found if name == 'min' else term > found, term, found)
                    return found
        raise Unclear(ast.unparse(node)[:80] if isinstance(node, ast.AST) else str(node))

    def block(self, nodes, env):
        """The result of some statements. A branch with no `return` joins the other branch again, so many `if` in a row stay small."""
        env = dict(env)
        for place, node in enumerate(nodes):
            match node:
                case ast.Return(value=ast.AST() as result):
                    return self.number(self.value(result, env)), env
                case ast.Assign(targets=targets, value=result) if all(isinstance(target, ast.Name) for target in targets):
                    env |= dict.fromkeys([target.id for target in targets], self.value(result, env))
                case ast.Assign(targets=[ast.Tuple(elts=names)], value=ast.Tuple(elts=parts)) if len(names) == len(parts) and all(isinstance(one, ast.Name) for one in names):
                    env |= {one.id: value for one, value in zip(names, [self.value(part, env) for part in parts], strict=True)}
                case ast.AnnAssign(target=ast.Name(id=name), value=ast.AST() as result):
                    env[name] = self.value(result, env)
                case ast.AugAssign(target=ast.Name(id=name), op=op, value=result):
                    env[name] = self.value(ast.BinOp(ast.Name(name), op, result), env)
                case ast.If(test=test, body=yes, orelse=no):
                    test = self.truth(self.value(test, env))
                    if any(isinstance(part, ast.Return) for part in ast.walk(node)):
                        one, two = (self.block([*way, *nodes[place + 1:]], env)[0] for way in (yes, no))
                        return self.pick(test, self.empty(None) if one is None else one, self.empty(None) if two is None else two), env
                    one, two = self.block(yes, env)[1], self.block(no, env)[1]
                    both = {name: [way[name] if name in way else self.empty(other[name]) for way, other in ((one, two), (two, one))] for name in {**one, **two}}
                    env = {name: a if a is b else self.pick(test, a, b) for name, (a, b) in both.items()}
                case ast.Expr(value=ast.Constant()) | ast.Pass() | ast.AnnAssign(value=None):
                    pass
                case _:
                    raise Unclear(ast.unparse(node)[:80])
        return None, env

    def read(self, code, inside):
        """The formula of the one function in the code. `inside` has the limits of the fields."""
        self.unset = []
        try:
            functions = [node for node in ast.parse(code).body if isinstance(node, ast.FunctionDef)]
            if len(functions) != 1 or [one.arg for one in functions[0].args.args] != list(self.cells):
                raise Unclear('not one function with the fields as arguments')
            result, _ = self.block(functions[0].body, self.cells)
        except (SyntaxError, ValueError, RecursionError, KeyError) as error:
            raise Unclear(type(error).__name__) from None
        if result is None:
            raise Unclear('no result')
        if self.unset:  # The function is clear if its result is the same for each value of the parts that a way does not set.
            solver, others = self.z3.Solver(), [self.z3.FreshConst(one.sort()) for one in self.unset]
            solver.set('timeout', LIMIT)
            solver.add(*inside, result != self.z3.substitute(result, *zip(self.unset, others, strict=True)))
            if solver.check() != self.z3.unsat:
                raise Unclear('a way with no result')
            result = self.z3.substitute(result, *((one, self.z3.BoolVal(False) if self.z3.is_bool(one) else self.z3.IntVal(0)) for one in self.unset))
        return result


def compare(fields, codes, first=False):
    """The classes of equal readings, and cases that tell them apart. {'class': [number or None for each code], 'why': {place: text}, 'cases': [[case, [the result of
    each class]], ...]}. None is a reading that is not clear. With `first`, each code is only compared with the first one: class 0 is right, and the other numbers say
    only that a code differs from it."""
    import z3
    cells = {name: z3.Bool(name) if kind == 'yes or no' else z3.Int(name) for name, kind in fields.items()}
    inside = [z3.And(cells[name] >= kind[0], cells[name] <= kind[1]) for name, kind in fields.items() if kind != 'yes or no']
    reader, classes, found, why, cases = Reader(z3, cells), [], [], {}, []

    def differ(one, two):
        solver = z3.Solver()
        solver.set('timeout', LIMIT)
        solver.add(*inside, one != two)
        answer = solver.check()
        if answer == z3.unknown:
            raise Unclear('Z3 gives no answer in time')
        if answer == z3.unsat:
            return None
        model = solver.model()
        return {name: model.eval(cell, model_completion=True) for name, cell in cells.items()}

    def plain(term):
        return z3.is_true(term) if z3.is_bool(term) else term.as_long()
    for place, code in enumerate(codes):
        try:
            formula, new = reader.read(code, inside), []
            for number, other in enumerate(classes[:1] if first else classes):
                case = differ(other, formula)
                if case is None:
                    found.append(number)
                    break
                new += [case] if case not in cases + new else []
            else:
                found.append(len(classes))
                classes.append(formula)
                cases += new
        except Unclear as error:
            found.append(None)
            why[place] = str(error)
    result = {'class': found, 'why': why, 'cases': []}
    for case in [] if first else cases:
        places = [(cells[name], value) for name, value in case.items()]
        result['cases'].append([{name: plain(value) for name, value in case.items()}, [z3.simplify(z3.substitute(formula, *places)).as_long() for formula in classes]])
    return result


def main():
    for text in sys.stdin:
        job = json.loads(text)
        print(json.dumps(compare(**job)), flush=True)


if __name__ == '__main__':
    main()
