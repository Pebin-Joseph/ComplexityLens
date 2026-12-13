"""Lexical n-grams and structural features for a regularized linear classifier."""

import builtins
import io
import keyword
import tokenize
from collections import Counter
from pathlib import Path

import numpy as np

KEEP = set(keyword.kwlist) | set(dir(builtins))


def grams(source):
    tokens = []
    previous = ''
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        value = token.string
        if token.type == tokenize.NAME:
            if value not in KEEP and previous != '.':
                value = 'ID'
        elif token.type == tokenize.NUMBER:
            value = value if value in {'0', '1', '2'} else 'NUM'
        elif token.type == tokenize.STRING:
            value = 'STR'
        elif token.type in (tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE):
            value = tokenize.tok_name[token.type]
        elif token.type != tokenize.OP:
            continue
        tokens.append(value)
        previous = value
    return Counter(' '.join(tokens[i:i + n]) for n in (1, 2, 3) for i in range(len(tokens) - n + 1))


def lexical_matrix(documents, vocabulary, idf):
    matrix = np.zeros((len(documents), len(vocabulary)))
    for row, document in enumerate(documents):
        for term, freq in document.items():
            col = vocabulary.get(term)
            if col is not None:
                matrix[row, col] = (1 + np.log(freq)) * idf[col]
    return matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)


class TokenModel:
    def __init__(self, path: Path):
        with np.load(path, allow_pickle=False) as data:
            self.vocabulary = {term: i for i, term in enumerate(data['terms'].tolist())}
            self.idf = data['idf']
            self.center = data['center']
            self.scale = data['scale']
            self.weights = data['weights']
            self.bias = data['bias']

    def predict(self, source, features):
        lexical = lexical_matrix([grams(source)], self.vocabulary, self.idf)[0]
        structural = (features - self.center) / self.scale
        vector = np.concatenate((lexical, structural))
        return int(np.argmax(vector @ self.weights + self.bias))
