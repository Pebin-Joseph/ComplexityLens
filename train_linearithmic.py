"""Select the evidence adjustment using validation and audit the reused contest split."""

import argparse
import ast
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np

from contest_model import ContestModel
from heads import CLASSES, LABELS, MODES, confusion, model_inputs, score, summarize
from linearithmic import adjust, cues
from structure import extract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    args = parser.parse_args()
    folder = Path(__file__).parent / 'models'
    card_path = folder / 'evaluation.json'
    card = json.loads(card_path.read_text(encoding='utf8'))
    manifest = json.loads((folder / 'split_manifest.json').read_text(encoding='utf8'))
    raw = args.dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    with np.load(args.cache) as cache:
        if (hashlib.sha256(raw).hexdigest() != card['dataset_sha256'] or
                str(cache['sha256']) != card['dataset_sha256'] or str(cache['revision']) != card['encoder_revision']):
            raise ValueError('Dataset or encoder mismatch')
        vectors = cache['embeddings']
    model = ContestModel(folder / 'contest.npz')

    def split(name, heads):
        labels, scores, flags, groups = [], [], [], []
        for entry in manifest[name]:
            i = entry['row'] - 1
            source = rows[i]['src']
            tree = ast.parse(source)
            if hashlib.sha256(ast.dump(tree).encode()).hexdigest() != entry['ast_sha256']:
                raise ValueError('Split manifest mismatch')
            features = extract(tree, explain=False)[0]
            embedding = vectors[i:i+1]
            inputs = model_inputs(embedding, np.array([features], dtype=np.float32))
            branches = {key: score(inputs[key], heads, key)[0] for key in MODES}
            scores.append(model.predict(source, features, embedding, branches, adjustment=False))
            labels.append(CLASSES.index(entry['class']))
            flags.append(cues(source))
            groups.append(entry['group'])
        return np.array(labels), np.array(scores), np.array(flags), groups

    def guesses(scores, flags, coefficients):
        return np.array([adjust(s, f, coefficients).argmax() for s, f in zip(scores, flags)])

    with np.load(folder / 'heads.npz') as heads:
        vy, vs, vf, _ = split('validation', heads)
        def rank(coefficients):
            g = guesses(vs, vf, coefficients)
            return (int((g == vy).sum()), -int(((vy == 3) & (g == 2)).sum()), -sum(coefficients))
        coefficients = max(itertools.product((0., .25, .5, .75, 1., 1.5, 2.), repeat=3), key=rank)
        ty, ts, tf, groups = split('test', heads)
    before, after = ts.argmax(axis=1), guesses(ts, tf, coefficients)
    misses = (ty == 3) & (before == 2)
    validation_before, validation_after = vs.argmax(axis=1), guesses(vs, vf, coefficients)
    report = dict(coefficients=list(coefficients), cue_order=['sort', 'repeated bisect', 'repeated heap operation'],
                  test_problems=len(set(groups)), validation_before=summarize(confusion(vy, validation_before)),
                  validation_after=summarize(confusion(vy, validation_after)),
                  test_before=summarize(confusion(ty, before)), test_after=summarize(confusion(ty, after)),
                  miss_cues=tf[misses].sum(axis=0).tolist(), misses_without_cues=int((~tf[misses].any(axis=1)).sum()),
                  misses_with_pair_in_top_two=int(sum(set(np.argsort(s)[-2:]) == {2, 3} for s in ts[misses])))
    card['linearithmic'] = report
    temporary = card_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding='utf8')
    temporary.replace(card_path)
    np.save(folder / 'linearithmic.npy', coefficients, allow_pickle=False)
    print('Coefficients', coefficients, 'miss cues', report['miss_cues'], 'no cues', report['misses_without_cues'],
          'pair in top two', report['misses_with_pair_in_top_two'])
    for name in ('validation_before', 'validation_after', 'test_before', 'test_after'):
        m = report[name]
        print(name, m['accuracy'], m['macro_f1'], 'nlogn->n', m['confusion'][3][2], 'n->nlogn', m['confusion'][2][3])


if __name__ == '__main__':
    main()
