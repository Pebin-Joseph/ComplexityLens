"""Regularized contest classifier with an independently calibrated score blend."""

import numpy as np

from heads import MODES, softmax
from linearithmic import adjust, cues
from token_model import grams, lexical_matrix


def combine(lexical, ast_features, embeddings, center, scale):
    return np.column_stack((lexical, (ast_features - center) / scale, embeddings))


class ContestModel:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as data:
            self.pack = {key: data[key] for key in data.files}
        self.vocab = {term: i for i, term in enumerate(self.pack['terms'].tolist())}
        calibration = path.with_name('linearithmic.npy')
        self.coefficients = np.load(calibration, allow_pickle=False) if calibration.is_file() else None

    def predict(self, source, features, embedding, branch_scores, *, adjustment=True):
        p = self.pack
        lexical = lexical_matrix([grams(source)], self.vocab, p['idf'])
        row = combine(lexical, [features], embedding, p['center'], p['scale'])
        learned = softmax((row @ p['weights'] + p['bias']) / p['temperature'])[0]
        ensemble = np.mean([branch_scores[mode] for mode in MODES], axis=0)
        scores = p['blend'] * learned + (1 - p['blend']) * ensemble
        if adjustment and self.coefficients is not None and set(np.argsort(scores)[-2:]) == {2, 3}:
            return adjust(scores, cues(source), self.coefficients)
        return scores
