"""Evaluate a fixed soft-voting ensemble and validation-defined review budgets."""

import argparse
import ast
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from heads import CLASSES, MODES, confusion, model_inputs, score, summarize
from structure import extract


def measure(probabilities, labels, threshold):
    accepted = probabilities.max(axis=1) >= threshold
    guesses = probabilities.argmax(axis=1)
    return dict(total=len(labels), accepted=int(accepted.sum()),
                correct=int(((guesses == labels) & accepted).sum()),
                accepted_by_class=np.bincount(labels[accepted], minlength=7).tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--models', type=Path, default=Path(__file__).parent / 'models')
    args = parser.parse_args()
    card_path = args.models / 'evaluation.json'
    card = json.loads(card_path.read_text(encoding='utf8'))
    manifest = json.loads((args.models / 'split_manifest.json').read_text(encoding='utf8'))
    raw = args.dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    with np.load(args.cache) as cache:
        digest = hashlib.sha256(raw).hexdigest()
        if digest != card['dataset_sha256'] or digest != str(cache['sha256']) or str(cache['revision']) != card['encoder_revision']:
            raise ValueError('Dataset or encoder revision differs from the trained experiment.')
        vectors = cache['embeddings']
    def predict(split, pack):
        entries = manifest[split]
        indices = [entry['row'] - 1 for entry in entries]
        features = []
        for i, entry in zip(indices, entries):
            tree = ast.parse(rows[i]['src'])
            if hashlib.sha256(ast.dump(tree).encode()).hexdigest() != entry['ast_sha256']:
                raise ValueError('Manifest row mismatch')
            features.append(extract(tree, explain=False)[0])
        inputs = model_inputs(vectors[indices], np.asarray(features, dtype=np.float32))
        scores = np.mean([score(inputs[key], pack, key).astype(float) for key in MODES], axis=0)
        return scores, np.array([CLASSES.index(entry['class']) for entry in entries])
    with np.load(args.models / 'heads.npz') as pack:
        validation, vy = predict('validation', pack)
        peaks = np.sort(validation.max(axis=1))[::-1]
        budgets = (1., .75, .50, .25)
        thresholds = [0. if fraction == 1 else float(peaks[math.ceil(len(peaks)*fraction)-1]) for fraction in budgets]
        test, ty = predict('test', pack)
    report = {}
    for name, scores, labels in [('validation', validation, vy), ('test', test, ty)]:
        report[name] = summarize(confusion(labels, scores.argmax(axis=1)))
    report['operating_points'] = [
        dict(target=fraction, threshold=t, validation=measure(validation, vy, t), test=measure(test, ty, t))
        for fraction, t in zip(budgets, thresholds)]
    report['default_target'] = .5
    card['ensemble'] = report
    temporary = card_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding='utf8')
    temporary.replace(card_path)
    print(report['validation']['macro_f1'], report['test']['macro_f1'], report['operating_points'][2])


if __name__ == '__main__':
    main()
