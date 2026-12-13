"""Train and select a contest model on the saved problem-group split."""

import argparse
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from contest_model import combine
from heads import CLASSES, LABELS, MODES, confusion, model_inputs, score, softmax, summarize
from structure import extract
from token_model import grams, lexical_matrix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    args = parser.parse_args()
    root = Path(__file__).parent / 'models'
    card_path = root / 'evaluation.json'
    card = json.loads(card_path.read_text(encoding='utf8'))
    manifest = json.loads((root / 'split_manifest.json').read_text(encoding='utf8'))
    raw = args.dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    with np.load(args.cache) as cache:
        if (hashlib.sha256(raw).hexdigest() != card['dataset_sha256']
                or str(cache['sha256']) != card['dataset_sha256']
                or str(cache['revision']) != card['encoder_revision']):
            raise ValueError('Dataset or encoder differs from the evaluated checkpoint.')
        cached = cache['embeddings']

    def split(name):
        entries = manifest[name]
        indices = [entry['row'] - 1 for entry in entries]
        features, docs, labels = [], [], []
        for index, entry in zip(indices, entries):
            row = rows[index]
            tree = ast.parse(row['src'])
            if hashlib.sha256(ast.dump(tree).encode()).hexdigest() != entry['ast_sha256']:
                raise ValueError('Manifest row mismatch')
            docs.append(grams(row['src']))
            features.append(extract(tree, explain=False)[0])
            labels.append(CLASSES.index(entry['class']))
        return docs, np.array(features, dtype=np.float32), cached[indices], np.array(labels)

    docs, features, embeddings, labels = split('train')
    df = Counter(term for document in docs for term in document)
    terms = sorted(df, key=lambda term: (-df[term], term))[:1100]
    vocab = {term: i for i, term in enumerate(terms)}
    idf = np.array([np.log((1 + len(docs)) / (1 + df[t])) + 1 for t in terms])
    center = features.mean(axis=0)
    scale = np.maximum(features.std(axis=0), .025) * np.sqrt(features.shape[1])

    def design(docs, features, embeddings):
        return combine(lexical_matrix(docs, vocab, idf), features, embeddings, center, scale)

    def baseline(features, embeddings, heads):
        inputs = model_inputs(embeddings, features)
        return np.mean([score(inputs[key], heads, key).astype(float) for key in MODES], axis=0)

    training = design(docs, features, embeddings)
    mean = training.mean(axis=0)
    training -= mean
    target = np.eye(len(CLASSES))[labels]
    prior = target.mean(axis=0)
    gram = training.T @ training
    rhs = training.T @ (target - prior)
    vd, vf, ve, vy = split('validation')
    validation = design(vd, vf, ve)
    best = None
    with np.load(root / 'heads.npz') as heads:
        original = baseline(vf, ve, heads)
        for penalty in (.1, 1., 10., 30.):
            weights = np.linalg.solve(gram + penalty * np.eye(len(gram)), rhs)
            bias = prior - mean @ weights
            logits = validation @ weights + bias
            temperatures = np.geomspace(.05, .5, 12)
            temperature = min(temperatures, key=lambda t: -np.log(softmax(logits / t)[np.arange(len(vy)), vy]).mean())
            learned = softmax(logits / temperature)
            for blend in (.25, .5, .75, 1.):
                mixed = blend * learned + (1 - blend) * original
                m = summarize(confusion(vy, mixed.argmax(axis=1)))
                selection = (m['accuracy'], m['macro_f1'])
                if best is None or selection > best[0]:
                    best = selection, weights, bias, temperature, blend, penalty
        (_, _), weights, bias, temperature, blend, penalty = best
        td, tf, te, ty = split('test')
        old = baseline(tf, te, heads)
        learned = softmax((design(td, tf, te) @ weights + bias) / temperature)
        guesses = (blend * learned + (1 - blend) * old).argmax(axis=1)
        previous = score(model_inputs(te, tf)['hybrid'], heads, 'hybrid').argmax(axis=1)
    metrics = summarize(confusion(ty, guesses))
    errors = [{'actual': LABELS[i], 'predicted': LABELS[j], 'before': int(((ty == i) & (previous == j)).sum()),
               'after': int(((ty == i) & (guesses == j)).sum())}
              for i in range(len(CLASSES)) for j in range(len(CLASSES)) if i != j]
    errors.sort(key=lambda row: row['before'], reverse=True)
    report = dict(validation_accuracy=best[0][0], validation_f1=best[0][1], penalty=penalty,
                  blend=blend, test=metrics, common_errors=errors[:5])
    print(json.dumps({**report, 'test': {key: metrics[key] for key in ('accuracy','macro_f1')}}, ensure_ascii=False))
    if metrics['accuracy'] <= card['ensemble']['test']['accuracy']:
        print('Candidate did not exceed the existing ensemble on the reused benchmark.')
        return
    np.savez_compressed(root / 'contest.npz', terms=terms, idf=idf, center=center, scale=scale,
                        weights=weights, bias=bias, temperature=temperature, blend=blend)
    card['contest_model'] = report
    temporary = card_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding='utf8')
    temporary.replace(card_path)


if __name__ == '__main__':
    main()
