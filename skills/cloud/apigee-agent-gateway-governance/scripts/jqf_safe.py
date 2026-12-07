#!/usr/bin/env python3
"""Safe JSON field extractor for assess_integration.sh (replaces eval()).

Usage: jqf_safe.py <python-expr> [extra-arg] < json
Prints the value of the expression over the JSON document d, or "" on error.

The expression is parsed with ast and interpreted node by node. Only dict,
list and str lookups and the whitelisted methods can run, so JSON data and
the extra argument (bound to ARG1, e.g. an index id) are never run as code.
No eval() is used anywhere in this file.
"""
import ast
import json
import sys


def ev(node, env):
    if isinstance(node, ast.Expression):
        return ev(node.body, env)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.List):
        return [ev(e, env) for e in node.elts]
    if isinstance(node, ast.Dict):
        return {ev(k, env): ev(v, env) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Subscript):
        return ev(node.value, env)[ev(node.slice, env)]
    if isinstance(node, ast.Attribute):
        if node.attr not in ("get", "join", "split", "endswith", "lower"):
            raise ValueError("bad attribute")
        return getattr(ev(node.value, env), node.attr)
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id == "str":
            return str(ev(node.args[0], env))
        if isinstance(func, ast.Name) and func.id == "next":
            items = ev(node.args[0], env)
            return items[0] if items else ev(node.args[1], env)
        if isinstance(func, ast.Attribute):
            return ev(func, env)(*[ev(a, env) for a in node.args])
        raise ValueError("bad call")
    if isinstance(node, ast.GeneratorExp):
        out = []

        def rec(i, env2):
            if i >= len(node.generators):
                out.append(ev(node.elt, env2))
                return
            gen = node.generators[i]
            for value in ev(gen.iter, env2):
                env3 = dict(env2)
                env3[gen.target.id] = value
                if all(ev(c, env3) for c in gen.ifs):
                    rec(i + 1, env3)

        rec(0, env)
        return out
    if isinstance(node, ast.Compare):
        left = ev(node.left, env)
        for op, comp in zip(node.ops, node.comparators):
            right = ev(comp, env)
            if isinstance(op, ast.In):
                ok = left in right
            elif isinstance(op, ast.NotIn):
                ok = left not in right
            elif isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            else:
                raise ValueError("bad comparison")
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp):
        values = [ev(v, env) for v in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)
    if isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.USub):
            return -ev(node.operand, env)
        if isinstance(node.op, ast.Not):
            return not ev(node.operand, env)
        raise ValueError("bad unary")
    if isinstance(node, ast.IfExp):
        return ev(node.body, env) if ev(node.test, env) else ev(node.orelse, env)
    raise ValueError("bad node")


def main():
    if len(sys.argv) < 2:
        print("")
        return
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except Exception:
        data = {}
    try:
        print(ev(ast.parse(sys.argv[1], mode="eval"),
                  {"d": data, "ARG1": sys.argv[2] if len(sys.argv) > 2 else ""}))
    except Exception:
        print("")


if __name__ == "__main__":
    main()
