"""Fit the token + AST baseline on the original problem-group split."""

import argparse
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from heads import CLASSES, confusion, summarize
from structure import extract
from token_model import grams, lexical_matrix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--models', type=Path, default=Path(__file__).parent / 'models')
    args = parser.parse_args()
    folder = args.models
    manifest = json.loads((folder / 'split_manifest.json').read_text(encoding='utf8'))
    card = json.loads((folder / 'evaluation.json').read_text(encoding='utf8'))
    raw = args.dataset.read_bytes()
    if hashlib.sha256(raw).hexdigest() != card['dataset_sha256']:
        raise ValueError('Dataset checksum mismatch')
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]

    def read_split(name):
        documents, structures, labels = [], [], []
        for entry in manifest[name]:
            row = rows[entry['row'] - 1]
            tree = ast.parse(row['src'])
            if hashlib.sha256(ast.dump(tree).encode()).hexdigest() != entry['ast_sha256']:
                raise ValueError('Split manifest mismatch')
            documents.append(grams(row['src']))
            structures.append(extract(tree, explain=False)[0])
            labels.append(CLASSES.index(row['complexity']))
        return documents, np.asarray(structures), np.asarray(labels)

    docs, structures, labels = read_split('train')
    df = Counter()
    for doc in docs:
        df.update(doc.keys())
    terms = sorted(df, key=lambda term: (-df[term], term))[:1200]
    vocab = {term: i for i, term in enumerate(terms)}
    idf = np.array([np.log((1 + len(docs)) / (1 + df[t])) + 1 for t in terms])
    center = structures.mean(axis=0)
    scale = np.maximum(.025, structures.std(axis=0)) * np.sqrt(structures.shape[1])

    def features(documents, ast_values):
        return np.column_stack((lexical_matrix(documents, vocab, idf), (ast_values - center) / scale))

    x = features(docs, structures)
    xmean = x.mean(axis=0)
    x -= xmean
    targets = np.eye(len(CLASSES))[labels]
    prior = targets.mean(axis=0)
    gram = x.T @ x
    rhs = x.T @ (targets - prior)
    val_docs, val_ast, val_labels = read_split('validation')
    validation = features(val_docs, val_ast)
    best_score = -1
    trials = {}
    for penalty in (.1, 1., 10.):
        weights = np.linalg.solve(gram + penalty * np.eye(len(gram)), rhs)
        bias = prior - xmean @ weights
        metrics = summarize(confusion(val_labels, (validation @ weights + bias).argmax(axis=1)))
        trials[str(penalty)] = metrics['macro_f1']
        if metrics['macro_f1'] > best_score:
            best_score = metrics['macro_f1']
            chosen, selected, intercept = penalty, weights, bias
    test_docs, test_ast, test_labels = read_split('test')
    test = features(test_docs, test_ast)
    result = summarize(confusion(test_labels, (test @ selected + intercept).argmax(axis=1)))
    np.savez_compressed(folder / 'token_ast.npz', terms=terms, idf=idf, center=center, scale=scale,
                        weights=selected, bias=intercept)
    card['token_ast'] = dict(penalty=chosen, vocabulary=len(terms), validation_f1=best_score,
                             validation_trials=trials, test=result)
    path = folder / 'evaluation.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding='utf8')
    temp.replace(path)
    print('Validation', trials, 'selected', chosen, 'test macro-F1', result['macro_f1'], 'accuracy', result['accuracy'])


if __name__ == '__main__':
    main()
