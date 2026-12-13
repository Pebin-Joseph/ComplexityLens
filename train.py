"""Train, select, calibrate and evaluate AST-only, CodeBERT-only and hybrid heads."""

import argparse
import ast
import hashlib
import json
import platform
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from encoder import MAX_TOKENS, REVISION
from heads import CLASSES, LABELS, MODES, WIDTHS, confusion, logits, model_inputs, softmax, summarize
from structure import FEATURES, SCHEMA, extract

SEED = 733
SPLITS = ('train', 'validation', 'test')
RATIOS = np.array([.70, .15, .15])


def prepare(rows, lengths):
    skipped = Counter()
    parents = {row['problem']: row['problem'] for row in rows}
    examples = defaultdict(list)

    def root(problem):
        while parents[problem] != problem:
            problem = parents[problem]
        return problem

    for index, row in enumerate(rows):
        if row['complexity'] not in CLASSES:
            skipped['unknown_label'] += 1
            continue
        if lengths[index] > MAX_TOKENS:
            skipped['over_512_tokens'] += 1
            continue
        try:
            syntax = ast.parse(row['src'])
            if not syntax.body:
                raise ValueError('Empty AST')
            signature = hashlib.sha256(ast.dump(syntax).encode()).hexdigest()
            features, _ = extract(syntax, explain=False)
        except (SyntaxError, ValueError, RecursionError):
            skipped['parse_failure'] += 1
            continue
        entries = examples[signature]
        if entries:
            parents[root(row['problem'])] = root(entries[0][1])
        entries.append((index, row['problem'], CLASSES.index(row['complexity']), features))
    kept = []
    for signature, entries in examples.items():
        if len({entry[2] for entry in entries}) > 1:
            skipped['conflicting_duplicate'] += len(entries)
            continue
        skipped['duplicate'] += len(entries) - 1
        index, problem, label, features = entries[0]
        kept.append((index, problem, root(problem), label, features, signature))
    return kept, dict(skipped)


def grouped_split(groups, y):
    rng = np.random.default_rng(SEED)
    members = defaultdict(list)
    for index, group in enumerate(groups):
        members[group].append(index)
    keys = sorted(members)
    rng.shuffle(keys)
    keys.sort(key=lambda key: len(members[key]), reverse=True)
    target = RATIOS[:, None] * np.bincount(y, minlength=len(CLASSES))
    counts = np.zeros_like(target)
    bins = [[], [], []]
    for key in keys:
        indices = members[key]
        addition = np.bincount(y[indices], minlength=len(CLASSES))
        denominator = np.maximum(target, 1)
        cost = ((counts + addition - target) ** 2 - (counts - target) ** 2) / denominator
        index = int(cost.sum(axis=1).argmin())
        counts[index] += addition
        bins[index].extend(indices)
    if (counts == 0).any():
        raise ValueError('Group assignment must preserve every class in all splits.')
    return [np.array(sorted(indices), dtype=int) for indices in bins]


def train_head(x, y, train, validation):
    rng = np.random.default_rng(SEED)
    mean = x[train].mean(axis=0)
    scale = np.maximum(x[train].std(axis=0), .025)
    normalized = (x - mean) / scale
    dims = (x.shape[1], *WIDTHS, len(CLASSES))
    weights = []
    for incoming, outgoing in zip(dims, dims[1:]):
        weights.extend([rng.normal(0, np.sqrt(2 / incoming), size=(incoming, outgoing)).astype(np.float32),
                        np.zeros(outgoing, dtype=np.float32)])
    m = [np.zeros_like(w) for w in weights]
    v = [np.zeros_like(w) for w in weights]
    targets = np.eye(len(CLASSES), dtype=np.float32)[y]
    best, best_f1, best_epoch = None, -1, 0
    step = 0
    history = []
    for epoch in range(1, 61):
        shuffled = rng.permutation(train)
        for offset in range(0, len(shuffled), 96):
            indices = shuffled[offset:offset + 96]
            sample = normalized[indices]
            first = np.maximum(sample @ weights[0] + weights[1], 0)
            first_mask = (rng.random(first.shape) >= .2).astype(np.float32) / .8
            first_drop = first * first_mask
            second = np.maximum(first_drop @ weights[2] + weights[3], 0)
            second_mask = (rng.random(second.shape) >= .2).astype(np.float32) / .8
            second_drop = second * second_mask
            probabilities = softmax(second_drop @ weights[4] + weights[5])
            output_error = (probabilities - targets[indices]) / len(indices)
            second_error = (output_error @ weights[4].T) * second_mask * (second > 0)
            first_error = (second_error @ weights[2].T) * first_mask * (first > 0)
            gradients = [sample.T @ first_error, first_error.sum(axis=0), first_drop.T @ second_error,
                         second_error.sum(axis=0), second_drop.T @ output_error, output_error.sum(axis=0)]
            step += 1
            for i, gradient in enumerate(gradients):
                if i % 2 == 0:
                    gradient += 0.0005 * weights[i]
                m[i] = .9 * m[i] + .1 * gradient
                v[i] = .999 * v[i] + .001 * gradient ** 2
                weights[i] -= .001 * (m[i] / (1 - .9 ** step)) / (np.sqrt(v[i] / (1 - .999 ** step)) + 1e-8)
        predicted = logits(normalized[validation], weights).argmax(axis=1)
        validation_f1 = summarize(confusion(y[validation], predicted))['macro_f1']
        history.append(round(validation_f1, 6))
        if validation_f1 > best_f1:
            best = [w.copy() for w in weights]
            best_f1, best_epoch = validation_f1, epoch
        if epoch >= best_epoch + 12:
            break
    selected_scores = logits(normalized[validation], best)
    temperatures = np.arange(.7, 3.05, .05)

    def loss(temperature):
        probabilities = softmax(selected_scores / temperature)
        return -np.log(np.maximum(probabilities[np.arange(len(validation)), y[validation]], 1e-12)).mean()

    temperature = float(min(temperatures, key=loss))
    return (mean, scale, best, temperature), {'epoch': best_epoch, 'validation_f1': best_f1,
                                             'validation_trace': history, 'temperature': temperature}


def evaluate(y, probabilities):
    guess = probabilities.argmax(axis=1)
    metrics = summarize(confusion(y, guess))
    peak = probabilities.max(axis=1)
    correct = guess == y
    reliability = []
    for bucket in range(10):
        mask = (peak >= bucket / 10) & (peak < (bucket + 1) / 10 if bucket < 9 else peak <= 1)
        if mask.any():
            reliability.append({'bin': bucket, 'support': int(mask.sum()), 'confidence': float(peak[mask].mean()),
                                'accuracy': float(correct[mask].mean())})
    metrics['ece'] = sum(abs(item['confidence'] - item['accuracy']) * item['support'] / len(y) for item in reliability)
    metrics['reliability'] = reliability
    ordered = (y < 6) & (guess < 6)
    metrics['mean_rank_error'] = float(np.abs(y[ordered] - guess[ordered]).mean()) if ordered.any() else None
    metrics['rank_error_support'] = int(ordered.sum())
    return metrics, guess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--output', type=Path, default=Path(__file__).parent / 'models')
    args = parser.parse_args()
    raw = args.dataset.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    cache = np.load(args.cache, allow_pickle=False)
    if str(cache['sha256']) != sha or str(cache['revision']) != REVISION:
        raise ValueError('The embedding cache does not match the dataset or encoder revision.')
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    kept, skipped = prepare(rows, cache['lengths'])
    original, problems, groups, labels, features, signatures = zip(*kept)
    y = np.array(labels)
    train, validation, test = grouped_split(groups, y)
    named = dict(zip(SPLITS, (train, validation, test)))
    print(f'{len(rows)} raw rows, {len(kept)} usable. Exclusions: {skipped}', flush=True)
    inputs = model_inputs(cache['embeddings'][np.array(original)], np.array(features, dtype=np.float32))
    trained = {mode: train_head(inputs[mode], y, train, validation) for mode in MODES}
    pack, results = {}, {}
    for mode, ((mean, scale, weights, temperature), selection) in trained.items():
        for i, weight in enumerate(weights):
            pack[f'{mode}_{i}'] = weight
        pack.update({f'{mode}_mean': mean, f'{mode}_scale': scale, f'{mode}_temperature': np.float32(temperature)})
        probabilities = softmax(logits((inputs[mode][test] - mean) / scale, weights) / temperature)
        metrics, predictions = evaluate(y[test], probabilities)
        # Aggregate test mistakes without redistributing original submissions.
        pairs = Counter((int(actual), int(guess)) for actual, guess in zip(y[test], predictions) if actual != guess)
        metrics['common_errors'] = [{'actual': LABELS[actual], 'predicted': LABELS[guess], 'count': count}
                                    for (actual, guess), count in pairs.most_common(5)]
        results[mode] = dict(selection, **metrics)
        print(f"{mode}: test macro-F1={metrics['macro_f1']:.4f}, selection epoch={selection['epoch']}", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.output / 'heads.npz', **pack)
    manifest = {name: [{'row': original[i] + 1, 'problem': problems[i], 'group': groups[i],
                        'class': CLASSES[y[i]], 'ast_sha256': signatures[i]} for i in indices]
                for name, indices in named.items()}
    (args.output / 'split_manifest.json').write_text(json.dumps(manifest, separators=(',', ':')), encoding='utf-8')
    summary = {'dataset': 'CodeComplex Python', 'dataset_sha256': sha, 'raw_rows': len(rows),
               'raw_problems': len({row['problem'] for row in rows}), 'usable_rows': len(kept),
               'exclusions': skipped, 'encoder_revision': REVISION, 'features': FEATURES,
               'schema': SCHEMA, 'class_keys': CLASSES, 'labels': LABELS, 'seed': SEED, 'numpy': np.__version__,
               'python': platform.python_version(), 'max_tokens': MAX_TOKENS, 'hidden_widths': WIDTHS,
               'splits': {name: {'rows': len(indices), 'groups': len({groups[i] for i in indices}),
                                 'class_counts': np.bincount(y[indices], minlength=len(CLASSES)).tolist()}
                          for name, indices in named.items()}, 'models': results}
    (args.output / 'evaluation.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
