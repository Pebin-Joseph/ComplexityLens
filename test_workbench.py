"""Checks for normal analyzer entry points and conservative AST rules."""

import ast
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app import InputError, Lab, function_outline, parse_source
from analysis_review import review_reasons
from structure import FEATURES, extract
from symbolic import estimate


def analyze_structure(code):
    return extract(ast.parse(code))[1]


class WorkbenchTest(unittest.TestCase):
    def test_binary_search_walkthrough_matches_source_and_bound(self):
        source = """def search(a, key):
    left = 0
    right = len(a) - 1
    while left <= right:
        center = (left + right) // 2
        if a[center] == key:
            return center
        elif a[center] < key:
            left = center + 1
        else:
            right = center - 1
    return -1
"""
        search = estimate(ast.parse(source))
        self.assertEqual(search['bound'], 'O(log n)')
        self.assertEqual(search['space']['auxiliary'], 'O(1)')
        self.assertEqual(search['binary_scene'], dict(start=2, loop=4, midpoint=5, found=7,
                                                      right=9, left=11, missing=12))
        self.assertEqual(estimate(ast.parse(source), {'fixed_lengths': {'a': 8}})['bound'], 'O(1)')
        self.assertIsNone(estimate(ast.parse(source.replace('left = center + 1', 'left = center'))))

    def test_input_assumptions_in_quick_check_and_full_analysis(self):
        lab = Lab(Path(__file__).parent / 'models')
        source = 'def f(items, visit):\n    for item in items:\n        visit(item)'
        self.assertTrue(lab.preview(source)['review'])
        fixed = {'fixed_lengths': {'items': 8}, 'callback_costs': {'visit': 'constant'}}
        self.assertEqual(lab.preview(source, fixed)['symbolic']['bound'], 'O(1)')
        self.assertEqual(lab.analyze(source, fixed)['symbolic']['bound'], 'O(1)')
        unknown = {'callback_costs': {'visit': 'unknown'}}
        result = lab.analyze(source, unknown)
        self.assertEqual(result['symbolic']['bound'], 'O(n · T(visit))')
        self.assertFalse(result['review'])
        self.assertTrue(lab.analyze(source)['review'])
        with self.assertRaises(InputError):
            lab.preview(source, {'fixed_lengths': {'items': True}})
        with self.assertRaises(InputError):
            lab.preview(source, {'callback_costs': {'visit': 'missing'}})

    def test_review_reasons_for_unknown_callbacks_and_growing_iterables(self):
        cases = {
            'def f(items, transform):\n    apply = transform\n    return [apply(x) for x in items]': 'unknown_callback',
            'def f(items, rank):\n    return sorted(items, key=rank)': 'unknown_callback',
            'def f(items, accept):\n    return list(filter(accept, items))': 'unknown_callback',
            'def f(queue):\n    pending = queue\n    for i, x in enumerate(pending):\n        if x > 0:\n            queue.extend([x-1])': 'iteration_mutation',
            'def f(xs):\n    for x in iter(xs):\n        xs += [x]': 'iteration_mutation',
            'def f(xs):\n    out=[]\n    for x in xs:\n        out.append(x)\n    return sorted(out)': None,
            'def f(xs):\n    for x in xs[:]:\n        xs.append(x)': None,
            'def f(items):\n    return sorted(items, key=lambda x: -x)': None,
            'def f(fn, funcs):\n    return [fn() for fn in funcs]': None,
            'def f(xs):\n    other=xs\n    xs=[]\n    for x in xs:\n        other.append(x)': None,
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                review = review_reasons(ast.parse(source))
                self.assertEqual([item['kind'] for item in review], [expected] if expected else [])

    def test_fixed_length_applies_only_to_the_scanned_parameter(self):
        from contest_cost import routed_cost

        def evidence(guard):
            code = f"def score(text, other):\n    assert {guard}\n    return text.count('a')"
            return routed_cost(ast.parse(code), 2, True)

        self.assertEqual(evidence('len(text) == 8')[0], 0)
        self.assertEqual(evidence('12 == len(text)')[0], 0)
        self.assertIsNone(evidence('len(other) == 8'))
        self.assertIsNone(evidence('len(text) == len(other)'))
        self.assertIsNone(evidence('len(text) != 8'))
        plain = ast.parse("def score(text):\n    return text.count('+') - text.count('-')")
        self.assertEqual(routed_cost(plain, 0, True)[0], 2)

    def test_reductions_require_known_bounds_and_scalar_work(self):
        from contest_cost import routed_cost

        def evidence(expression):
            return routed_cost(ast.parse(f'def f(values):\n    return {expression}'), 0, False)

        self.assertEqual(evidence('sum(min(values[j:]) for j in range(len(values)))')[0], 4)
        self.assertEqual(evidence('max(range(len(values)), key=lambda k: -values[k])')[0], 2)
        self.assertEqual(evidence('any(ch.isdigit() for pos,ch in enumerate(values))')[0], 2)
        self.assertEqual(evidence('sorted(values)[-1]')[0], 3)
        self.assertIsNone(evidence('sum(sum(values[:j%3]) for j in range(len(values)))'))
        self.assertIsNone(evidence('max(range(len(values)), key=lambda k: sum(values[:k]))'))
        self.assertIsNone(evidence('sorted(values, key=custom)[0]'))

    def test_scalar_and_scan_evidence(self):
        from contest_cost import routed_cost

        def evidence(expression, selected):
            return routed_cost(ast.parse('def f(a, b):\n    return ' + expression), selected, True)

        self.assertEqual(evidence('max(0, a-b)', 2)[0], 0)
        self.assertEqual(evidence('sum(abs(x) for x in a) + b.count(1)', 0)[0], 2)
        self.assertIsNone(evidence('max(a)-min(b)', 2))
        self.assertIsNone(evidence('sum(x.count(1) for x in a)', 0))
        self.assertIsNone(evidence('(1,) * sum(a)', 0))

    def test_insort_evidence_distinguishes_growth_from_bounded_storage(self):
        from contest_cost import cost_evidence

        source = ('from bisect import insort_right as add\n'
                  'def order(items):\n'
                  '    values = []\n'
                  '    for item in items:\n'
                  '        add(values, item)\n'
                  '    return len(values)\n')
        self.assertEqual(cost_evidence(ast.parse(source))[0], 4)
        fixed = source.replace('        add(values, item)', '        add(values, item)\n        if len(values) > 8:\n            values.pop()')
        self.assertIsNone(cost_evidence(ast.parse(fixed)))

    def test_position_list_evidence_requires_ordered_build_and_read_only_queries(self):
        from contest_cost import cost_evidence

        source = (
            'from collections import defaultdict as buckets\n'
            'from bisect import bisect_right as search\n'
            'def count(values, queries):\n'
            '    groups = buckets(list)\n'
            '    for index, value in enumerate(values, 1):\n'
            '        groups[value].append(index)\n'
            '    return [search(groups[value], limit) for value, limit in queries]\n'
        )
        self.assertEqual(cost_evidence(ast.parse(source))[0], 3)
        self.assertIsNone(cost_evidence(ast.parse(source.replace('append(index)', 'append(-index)'))))
        self.assertIsNone(cost_evidence(ast.parse(source.replace('    return [', '    groups.clear()\n    return ['))))

    def test_linearithmic_adjustment_only_redistributes_the_competing_pair(self):
        import numpy as np
        from linearithmic import adjust, cues

        flags = cues('def scan(data):\n    return sorted(data)')
        scores = np.array([.1, .05, .4, .3, .1, .03, .02])
        result = adjust(scores, flags, np.array([.75, 0, 0]))
        self.assertEqual(result.argmax(), 3)
        self.assertAlmostEqual(result[2] + result[3], scores[2] + scores[3])
        np.testing.assert_array_equal(result[[0, 1, 4, 5, 6]], scores[[0, 1, 4, 5, 6]])
        unrelated = scores[[2, 1, 0, 3, 4, 5, 6]]
        np.testing.assert_array_equal(adjust(unrelated, flags, np.array([.75, 0, 0])), unrelated)

    def test_function_outline_preserves_decorated_nested_source(self):
        source = 'class C:\n    @staticmethod\n    def f():\n        def inner():\n            return 1\n        return inner()'
        outline = function_outline(source)['functions']
        self.assertEqual([(entry['name'], entry['start'], entry['end']) for entry in outline],
                         [('C.f', 2, 6), ('C.f.inner', 4, 5)])
        fragment = function_outline(source, 3)['source']
        self.assertTrue(fragment.startswith('@staticmethod'))
        self.assertIsInstance(ast.parse(fragment).body[0], ast.FunctionDef)
        with self.assertRaises(InputError):
            function_outline(source, 1)

    def test_invalid_source_reports_location_and_never_needs_checkpoint(self):
        with TemporaryDirectory() as directory, self.assertRaises(InputError) as caught:
            Lab(Path(directory)).analyze('def incomplete(:\n    pass')
        self.assertEqual(caught.exception.line, 1)
        self.assertIsNotNone(caught.exception.column)

    def test_rejects_empty_and_oversized(self):
        for text in ('', '# Comment only', 'a' * 32769):
            with self.subTest(text=text[:20]), self.assertRaises(InputError):
                parse_source(text)

    def test_analysis_does_not_execute_code(self):
        sample = "raise RuntimeError('This must never be executed.')"
        with TemporaryDirectory() as directory, self.assertRaises(FileNotFoundError):
            Lab(Path(directory)).analyze(sample)

    def test_loop_nesting_distinguishes_fixed_bounds(self):
        data = analyze_structure('for value in values:\n    for i in range(8):\n        total += i')
        self.assertEqual(data['features']['loop depth'], 2)
        self.assertEqual(data['features']['growing loop depth'], 1)
        self.assertEqual(len(data['features']), len(FEATURES))
        self.assertEqual(data['evidence'][1]['line'], 2)

    def test_membership_rules_require_evidence(self):
        yes = 'def test(values: list, queries):\n    for x in queries:\n        if x in values:\n            return x'
        self.assertEqual(analyze_structure(yes)['findings'][0]['line'], 3)
        self.assertFalse(analyze_structure(yes.replace(': list', ': set'))['findings'])
        self.assertFalse(analyze_structure(yes.replace('if x in values:', 'values.append(x)\n        if x in values:'))['findings'])
        self.assertFalse(analyze_structure(yes.replace(': list', ''))['findings'])

    def test_sort_and_prefix_sum_require_stable_data(self):
        template = 'def test(values: list, queries):\n    for a, b in queries:\n        result = %s'
        self.assertEqual(analyze_structure(template % 'sorted(values)')['findings'][0]['title'], 'Reuse a stable sorted view')
        self.assertEqual(analyze_structure(template % 'sum(values[a:b])')['findings'][0]['title'], 'Precompute prefix sums')
        appended = (template % 'sum(values[a:b])').replace('result = sum(values[a:b])', 'results.append(sum(values[a:b]))')
        self.assertEqual(analyze_structure(appended)['findings'][0]['title'], 'Precompute prefix sums')
        self.assertFalse(analyze_structure(template % 'sum(values[a:b:2])')['findings'])
        self.assertFalse(analyze_structure(template % 'sorted(values, key=custom)')['findings'])

    def test_queue_and_recursion_rules(self):
        queue = 'left = []\nwhile left:\n    left.pop(0)'
        self.assertEqual(analyze_structure(queue)['findings'][0]['line'], 3)
        self.assertFalse(analyze_structure(queue.replace('[]', '{}'))['findings'])
        recur = 'def f(n):\n    if n < 2:\n        return n\n    return f(n - 1) + f(n - 2)'
        self.assertEqual(analyze_structure(recur)['findings'][0]['title'], 'Cache overlapping recursive states')
        self.assertFalse(analyze_structure(recur.replace('f(n - 2)', '1'))['findings'])

    def test_saved_split_contains_no_repeated_problems_or_exact_asts(self):
        path = Path(__file__).parent / 'models' / 'split_manifest.json'
        if not path.is_file():
            self.skipTest('Run train.py to produce the pinned split manifest.')
        manifest = json.loads(path.read_text(encoding='utf-8'))
        for field in ('problem', 'group', 'ast_sha256'):
            used = set()
            for entries in manifest.values():
                keys = {entry[field] for entry in entries}
                self.assertFalse(keys & used, field)
                used.update(keys)

    def test_trained_inference_contract(self):
        directory = Path(__file__).parent / 'models'
        if not (directory / 'heads.npz').is_file():
            self.skipTest('Run train.py to produce the trained checkpoint.')
        lab = Lab(directory)
        result = lab.analyze('def sum_all(values):\n    return sum(values)\n')
        self.assertEqual(set(result['models']), {'ast', 'codebert', 'hybrid'})
        for model in result['models'].values():
            self.assertEqual(len(model['probabilities']), 7)
            self.assertAlmostEqual(sum(model['probabilities']), 1, places=6)
        with self.assertRaises(ValueError):
            lab.analyze('\n'.join('x = x + 1' for _ in range(700)))

    def test_classroom_routing_uses_source_and_defers_on_external_calls(self):
        directory = Path(__file__).parent / 'models'
        if not (directory / 'classroom.npz').is_file():
            self.skipTest('Build the classroom training bank first.')
        lab = Lab(directory)
        result = lab.analyze('def shifted_total(entries):\n    s = 7\n    for entry in entries:\n        s += entry - 3\n    return s')
        self.assertEqual(result['classroom']['label'], 'O(n)')
        self.assertAlmostEqual(sum(result['classroom']['probabilities']), 1)
        self.assertIsNone(lab.analyze('def hidden(x):\n    return another_algorithm(x)')['classroom'])

    def test_symbolic_bounds_and_abstention(self):
        cases = {
            'def lookup(xs: list, keys):\n    for key in keys:\n        if key in xs:\n            return 1\n    return 0': 'O(n · m)',
            'def fixed(xs):\n    total = 0\n    for x in xs:\n        for i in range(8):\n            total += i + x\n    return total': 'O(n)',
            'def halve(n):\n    while n > 1:\n        n //= 2\n    return n': 'O(log n)',
            'def sort(xs):\n    ys = sorted(xs)\n    return ys[0]': 'O(n · log n)',
            'def seq(xs):\n    total = 0\n    for value in [sum(xs)]:\n        total += value\n    return total': 'O(n)',
        }
        for snippet, bound in cases.items():
            with self.subTest(snippet=snippet):
                self.assertEqual(estimate(ast.parse(snippet))['bound'], bound)
        self.assertIsNone(estimate(ast.parse('def uncertain(xs):\n    return unknown(xs)')))

    def test_symbolic_sort_tracks_collection_growth(self):
        source = """def analyze_pairs(arr):
    n = len(arr)
    result = []
    for i in range(n):
        for j in range(i + 1, n):
            total = arr[i] + arr[j]
            if total % 2 == 0:
                result.append(total)
    result.sort()
    return result
"""
        result = estimate(ast.parse(source))
        self.assertEqual(result['bound'], 'O(n² · log n)')
        self.assertEqual(result['inputs'], {'n': 'len(arr)'})
        self.assertEqual(result['pair_scene'], {'pairs': 5, 'filter': 7, 'growth': 8, 'sort': 9})
        self.assertIsNone(estimate(ast.parse(source.replace('% 2 == 0', '% 2 == 1')))['pair_scene'])
        self.assertEqual(result['space']['output'], 'O(n²)')
        self.assertEqual(result['space']['auxiliary'], 'O(n²)')
        self.assertEqual({(row['line'], row['kind'], row['bound']) for row in result['work']}, {
            (4, 'Time', 'O(n²)'), (8, 'Storage', 'O(n²)'),
            (9, 'Storage', 'O(n²)'), (9, 'Time', 'O(n² · log n)'),
        })
        self.assertEqual(estimate(ast.parse(source.replace('    result.sort()\n', '')))['bound'], 'O(n²)')
        self.assertEqual(estimate(ast.parse(source.replace('range(i + 1, n)', 'range(8)')))['bound'], 'O(n · log n)')
        self.assertIsNone(estimate(ast.parse(source.replace('range(n)', 'result'))))
        self.assertIsNone(estimate(ast.parse(source.replace('    result.sort()', '    result = arr\n    result.sort()'))))
        self.assertIsNone(estimate(ast.parse(source.replace('            total', '            i = -n\n            total'))))

    def test_symbolic_space_distinguishes_output_and_auxiliary_allocations(self):
        cases = [
            ('def count(xs):\n    total=0\n    for x in xs:\n        total+=x\n    return total', 'O(1)', 'O(1)'),
            ('def combine(xs, ys):\n    out=[]\n    for x in xs:\n        for y in ys:\n            out.append(x-y)\n    return out', 'O(n · m)', 'O(1)'),
            ('def pick(xs):\n    copy=sorted(xs)\n    return copy[0]', 'O(1)', 'O(n)'),
            ('def rank(xs):\n    return sorted(xs)', 'O(n)', 'O(n)'),
            ('def rank(xs):\n    xs.sort()\n    return xs', 'O(1)', 'O(n)'),
            ('def pick(xs, flag):\n    out=[]\n    for x in xs:\n        out.append(x)\n    if flag:\n        return out', 'O(n)', 'O(n)'),
        ]
        lab = Lab(Path(__file__).parent / 'models')
        for source, output, auxiliary in cases:
            with self.subTest(source=source):
                space = lab.preview(source)['symbolic']['space']
                self.assertEqual((space['output'], space['auxiliary']), (output, auxiliary))
        callback = lab.preview('def apply(xs, visit):\n    for x in xs:\n        visit(x)',
                               {'callback_costs': {'visit': 'constant'}})
        self.assertIsNone(callback['symbolic']['space'])

    def test_sort_without_a_key_uses_the_input_collection_size(self):
        source = 'def inspect(values):\n    values.sort()\n    return values[-1]'
        self.assertEqual(estimate(ast.parse(source))['bound'], 'O(n · log n)')
        self.assertIsNone(estimate(ast.parse(source.replace('.sort()', '.sort(key=helper)'))))


if __name__ == '__main__':
    unittest.main()
