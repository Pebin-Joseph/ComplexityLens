"""Local, static-only Python analyzer and research dashboard."""

import argparse
import io
import tokenize
import ast
import json
import logging
import mimetypes
import secrets
import threading
import time
import textwrap
import webbrowser
from http import HTTPStatus
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from encoder import Encoder, MAX_TOKENS, REVISION, TokenLimit
from structure import FEATURES, SCHEMA, extract
from symbolic import estimate
from analysis_review import review_reasons
from presentation import auto_decision
from contest_cost import routed_cost

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 32_768
MAX_REQUEST = 250_000
WARNINGS = [
    'Model scores describe the seven training categories. Short classroom functions can differ from contest submissions.',
    'The AST evidence describes source patterns. Input dimensions, library behavior, aliasing and recursion may require manual review.',
    'NP-hard* is the benchmark’s np label. A prediction in this category does not establish NP-hardness or an exponential bound.',
]
FILES = {'/': 'static/index.html', '/app.css': 'static/app.css', '/app.js': 'static/app.js',
         '/library-motion.js': 'static/library-motion.js',
         '/analysis-scene.js': 'static/analysis-scene.js',
         '/examples.js': 'static/examples.js', '/workspace.css': 'static/workspace.css'}


class InputError(ValueError):
    def __init__(self, message, line=None, column=None):
        super().__init__(message)
        self.line = line
        self.column = column


def analysis_trace(tree, source):
    """Small lexical and syntax samples for the prediction animation."""
    lines = [line if len(line) <= 48 else line[:47] + '…' for line in source.splitlines() if line.strip()][:3]
    words = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.string.strip() and token.type != tokenize.COMMENT:
                words.append(token.string if len(token.string) <= 16 else token.string[:15] + '…')
            if len(words) == 8:
                break
    except (IndentationError, tokenize.TokenError):
        return None
    if not words or not tree.body:
        return None
    nodes = []
    queue = [(tree.body[0], -1, 0)]
    for node, parent, depth in queue:
        index = len(nodes)
        nodes.append((type(node).__name__, parent, depth))
        if depth < 2:
            children = [child for child in ast.iter_child_nodes(node) if not isinstance(child, ast.expr_context)]
            queue.extend((child, index, depth + 1) for child in children[:2])
    return dict(lines=lines, words=words, nodes=nodes)


def parse_source(source: str) -> ast.AST:
    if not isinstance(source, str) or not source.strip():
        raise InputError('Add a Python snippet to analyze.')
    try:
        if len(source.encode('utf-8')) > MAX_BYTES:
            raise InputError('This snippet exceeds the 32 KiB source limit. Select a smaller function.')
    except UnicodeEncodeError as error:
        raise InputError('The source contains invalid Unicode.') from error
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise InputError(error.msg, error.lineno, error.offset) from error
    except (ValueError, RecursionError, OverflowError) as error:
        raise InputError('Python could not parse this snippet within the supported limits.') from error
    if not tree.body:
        raise InputError('Add at least one Python statement.')
    return tree


def static_analysis(tree, assumptions=None):
    if assumptions is not None and not isinstance(assumptions, dict):
        raise InputError('Input assumptions must be an object.')
    assumptions = assumptions or {}
    fixed = assumptions.get('fixed_lengths', {})
    callbacks = assumptions.get('callback_costs', {})
    if (assumptions.keys() - {'fixed_lengths', 'callback_costs'} or not isinstance(fixed, dict)
            or not isinstance(callbacks, dict)):
        raise InputError('Expected fixed lengths and callback costs.')
    if fixed or callbacks:
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        if len(functions) != 1:
            raise InputError('Apply input assumptions to one function at a time.')
        args = functions[0].args
        names = {arg.arg for arg in args.posonlyargs + args.args}
        if (fixed.keys() | callbacks.keys()) - names or fixed.keys() & callbacks.keys():
            raise InputError('Use distinct parameter names from the function for lengths and callback costs.')
        if any(type(length) is not int or not 0 <= length <= 1_000_000_000 for length in fixed.values()):
            raise InputError('Fixed lengths must be whole numbers between 0 and 1,000,000,000.')
        if any(not isinstance(cost, str) or cost not in (names - callbacks.keys()) | {'constant', 'unknown'}
               for cost in callbacks.values()):
            raise InputError('Set callback costs to constant, unknown, or the name of a sequence parameter.')
    bound = estimate(tree, assumptions)
    resolved = set(bound.pop('resolved_callbacks', ())) if bound else set()
    review = [issue for issue in review_reasons(tree) if (issue['line'], issue['parameter']) not in resolved]
    return dict(symbolic=bound, review=review, input_assumptions=assumptions)


def function_outline(source, selected_line=None):
    tree = parse_source(source)
    stack = [(tree, '')]
    entries = []
    lines = source.split('\n')
    while stack:
        node, scope = stack.pop()
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = f'{scope}.{node.name}' if scope else node.name
            if not isinstance(node, ast.ClassDef):
                start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
                entry = dict(name=scope, definition=node.lineno, start=start, end=node.end_lineno)
                if node.lineno == selected_line:
                    fragment = textwrap.dedent('\n'.join(lines[start - 1:node.end_lineno]))
                    try:
                        equivalent = ast.dump(ast.parse(fragment)) == ast.dump(ast.Module(body=[node], type_ignores=[]))
                    except (SyntaxError, ValueError):
                        equivalent = False
                    entry.update(source=fragment if equivalent else ast.unparse(node), reformatted=not equivalent)
                    return entry
                entries.append(entry)
        stack.extend((child, scope) for child in ast.iter_child_nodes(node))
    if selected_line is not None:
        raise InputError('Select a function from the current outline.')
    return {'functions': sorted(entries, key=lambda item: item['definition'])}


class Lab:
    def __init__(self, directory: Path):
        self.directory = directory
        self.encoder = None
        self.pack = None
        self.review_point = None
        self.token_model = None
        self.classroom_model = None
        self.contest_model = None
        self.lock = threading.Lock()
        self.cached_analysis = lru_cache(maxsize=8)(self.analyze_uncached)

    def metadata(self):
        from heads import CLASSES, WIDTHS

        card_path = self.directory / 'evaluation.json'
        if not card_path.is_file():
            raise FileNotFoundError('The trained checkpoint and evaluation are missing.')
        card = json.loads(card_path.read_text(encoding='utf-8'))
        if (card['schema'] != SCHEMA or card['features'] != list(FEATURES) or card['class_keys'] != list(CLASSES)
                or card['encoder_revision'] != REVISION or card['hidden_widths'] != list(WIDTHS)
                or card['max_tokens'] != MAX_TOKENS):
            raise ValueError('Checkpoint metadata is incompatible with this app version.')
        return card

    def prepare(self):
        with self.lock:
            if self.encoder is None:
                import numpy as np
                from classroom import ClassroomModel
                from contest_model import ContestModel
                from token_model import TokenModel

                ensemble_card = self.metadata().get('ensemble', {})
                self.review_point = next((p for p in ensemble_card.get('operating_points', [])
                                          if p['target'] == ensemble_card['default_target']), None)
                with np.load(self.directory / 'heads.npz', allow_pickle=False) as saved:
                    self.pack = {key: saved[key] for key in saved.files}
                token_path = self.directory / 'token_ast.npz'
                if token_path.exists():
                    self.token_model = TokenModel(token_path)
                classroom_path = self.directory / 'classroom.npz'
                if classroom_path.exists():
                    self.classroom_model = ClassroomModel(classroom_path)
                contest_path = self.directory / 'contest.npz'
                if contest_path.exists():
                    self.contest_model = ContestModel(contest_path)
                self.encoder = Encoder(self.directory)

    def analyze(self, source, assumptions=None):
        start = time.perf_counter()
        if not isinstance(source, str):
            raise InputError('Add a Python snippet to analyze.')
        interpreted = static_analysis(parse_source(source), assumptions) if assumptions is not None else {}
        result = self.cached_analysis(source)
        report = dict(result, **interpreted, latency_ms=round((time.perf_counter() - start) * 1000, 1))
        report['decision'] = auto_decision(report)
        return report

    def preview(self, source, assumptions=None):
        tree = parse_source(source)
        try:
            _, details = extract(tree)
            return dict(details, **static_analysis(tree, assumptions), lines=len(source.splitlines()))
        except RecursionError as error:
            raise InputError('The syntax tree is too deeply nested. Analyze a smaller function.') from error

    def analyze_uncached(self, source):
        tree = parse_source(source)
        try:
            ast_vector, details = extract(tree)
        except RecursionError as error:
            raise InputError('The syntax tree is too deeply nested. Analyze a smaller function.') from error
        import numpy as np
        from heads import LABELS, MODES, NAMES, model_inputs, score

        self.prepare()
        with self.lock:
            token_ids = self.encoder.tokens([source])
            embedding = self.encoder.embed(token_ids)
        inputs = model_inputs(embedding, np.array([ast_vector], dtype=np.float32))
        models = {}
        for mode in MODES:
            probabilities = score(inputs[mode], self.pack, mode)[0]
            order = probabilities.argsort()[::-1]
            top = int(order[0])
            models[mode] = {'index': top, 'label': LABELS[top], 'name': NAMES[top],
                            'score': float(probabilities[top]), 'gap': float(probabilities[top] - probabilities[order[1]]),
                            'probabilities': [float(p) for p in probabilities]}
        average = np.mean([models[mode]['probabilities'] for mode in MODES], axis=0)
        winner = int(average.argmax())
        consensus = dict(label=LABELS[winner], score=float(average[winner]), probabilities=average.tolist(),
                         agreement=sum(models[key]['index'] == winner for key in MODES))
        if self.review_point:
            consensus.update(threshold=self.review_point['threshold'],
                             review=consensus['score'] < self.review_point['threshold'])
        token_label = LABELS[self.token_model.predict(source, ast_vector)] if self.token_model else None
        classroom = self.classroom_model.predict(tree, details['features'], models['hybrid']['probabilities']) if self.classroom_model else None
        contest_scores = average
        if self.contest_model and not classroom:
            contest_scores = self.contest_model.predict(source, ast_vector, embedding,
                                                        {key: models[key]['probabilities'] for key in MODES})
        order = contest_scores.argsort()
        top = int(order[-1])
        contest = dict(index=top, label=LABELS[top], name=NAMES[top], score=float(contest_scores[top]),
                       gap=float(contest_scores[top] - contest_scores[order[-2]]), probabilities=contest_scores.tolist(),
                       route='Contest classifier' if self.contest_model and not classroom else 'Contest ensemble')
        top_class = (classroom or contest)['index']
        reason = routed_cost(tree, top_class, bool(classroom))
        override = dict(label=LABELS[reason[0]], reason=reason[1]) if reason else None
        return dict(details, models=models, ensemble=consensus, token_ast=token_label, classroom=classroom, contest=contest, contest_evidence=override, labels=LABELS, warnings=WARNINGS, schema=SCHEMA, **static_analysis(tree),
                    trace=analysis_trace(tree, source), tokens=len(token_ids[0]), token_limit=MAX_TOKENS, lines=len(source.splitlines()))


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', len(data))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, value):
        self.respond(status, json.dumps(value, ensure_ascii=False).encode(), 'application/json; charset=utf-8')

    def local_host(self):
        port = self.server.server_address[1]
        return self.headers.get('Host') in {f'127.0.0.1:{port}', f'localhost:{port}'}

    def do_GET(self):
        if not self.local_host():
            self.send_json(HTTPStatus.FORBIDDEN, {'error': 'Open the app using its local address.'})
            return
        path = self.path.split('?', 1)[0]
        if path == '/api/status':
            self.send_json(HTTPStatus.OK, {'key': self.server.request_key, 'max_bytes': MAX_BYTES,
                                          'desktop': hasattr(self.server, 'workspace'),
                                          'ready': all((self.server.lab.directory / name).is_file() for name in
                                                       ('encoder.onnx', 'tokenizer.json', 'heads.npz', 'evaluation.json'))})
        elif path == '/api/evaluation':
            try:
                card = self.server.lab.metadata()
                audit_path = self.server.lab.directory / 'classroom_audit.json'
                if audit_path.is_file():
                    card['classroom_audit'] = json.loads(audit_path.read_text(encoding='utf8'))
                external_path = self.server.lab.directory / 'unseen_contests.json'
                if external_path.is_file():
                    card['unseen_contests'] = json.loads(external_path.read_text(encoding='utf8'))
                self.send_json(HTTPStatus.OK, card)
            except (OSError, ValueError, KeyError):
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'Evaluation artifacts are missing or incompatible.'})
        elif path in FILES:
            file_path = ROOT / FILES[path]
            kind = mimetypes.guess_type(file_path.name)[0] or 'application/octet-stream'
            self.respond(HTTPStatus.OK, file_path.read_bytes(), kind)
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {'error': 'Page not found.'})

    def do_POST(self):
        if (not self.local_host() or self.path not in {'/api/analyze', '/api/preview', '/api/outline', '/api/workspace'}
                or not secrets.compare_digest(self.headers.get('X-Workbench-Key', ''), self.server.request_key)):
            self.send_json(HTTPStatus.FORBIDDEN, {'error': 'Reload the local workbench before submitting.'})
            return
        if self.headers.get_content_type() != 'application/json':
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {'error': 'Expected a JSON source submission.'})
            return
        try:
            length = int(self.headers.get('Content-Length', 0))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_REQUEST:
            self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {'error': 'Submission size is outside the supported limit.'})
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise InputError('Expected a Python source field.')
            if self.path == '/api/outline':
                result = function_outline(body.get('source'), body.get('line'))
            elif self.path == '/api/preview':
                result = self.server.lab.preview(body.get('source'), body.get('assumptions'))
            elif self.path == '/api/workspace':
                workspace = getattr(self.server, 'workspace', None)
                if workspace is None:
                    self.send_json(HTTPStatus.NOT_FOUND, {'error': 'Desktop workspace unavailable.'})
                    return
                result = workspace(body)
            else:
                result = self.server.lab.analyze(body.get('source'), body.get('assumptions'))
        except InputError as error:
            self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {'error': str(error), 'line': error.line, 'column': error.column})
        except TokenLimit as error:
            self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {'error': str(error), 'tokens': error.count})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(HTTPStatus.BAD_REQUEST, {'error': 'The request could not be decoded.'})
        except Exception:
            logging.exception('Analysis failed in the local runtime')
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'Could not load or run the local model. Check the terminal and setup guide.'})
        else:
            self.send_json(HTTPStatus.OK, result)

    def log_message(self, *_):
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--models', type=Path, default=ROOT / 'models')
    parser.add_argument('--open', action='store_true', help='Open the workbench in the default browser.')
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    except OSError:
        if args.port != 8765:
            raise
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    with server:
        configure_server(server, args.models)
        address = f'http://127.0.0.1:{server.server_address[1]}/'
        print(f'ComplexityLens is running at {address} (Ctrl+C to stop)', flush=True)
        if args.open:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def configure_server(server, models):
    server.lab = Lab(models)
    server.request_key = secrets.token_urlsafe(20)


if __name__ == '__main__':
    main()
