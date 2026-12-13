"""Shared downstream architecture for the three controlled ablations."""

import numpy as np

CLASSES = ('constant', 'logn', 'linear', 'nlogn', 'quadratic', 'cubic', 'np')
LABELS = ('O(1)', 'O(log n)', 'O(n)', 'O(n log n)', 'O(n²)', 'O(n³)', 'NP-hard*')
NAMES = ('Constant', 'Logarithmic', 'Linear', 'Linearithmic', 'Quadratic', 'Cubic', 'Benchmark category')
MODES = ('ast', 'codebert', 'hybrid')
WIDTHS = (96, 48)


def softmax(scores):
    stabilized = scores - scores.max(axis=1, keepdims=True)
    exponent = np.exp(stabilized)
    return exponent / exponent.sum(axis=1, keepdims=True)


def logits(x, weights):
    first = np.maximum(x @ weights[0] + weights[1], 0)
    second = np.maximum(first @ weights[2] + weights[3], 0)
    return second @ weights[4] + weights[5]


def model_inputs(embedding, structure):
    return {'ast': structure, 'codebert': embedding, 'hybrid': np.concatenate((embedding, structure), axis=1)}


def score(x, pack, mode):
    data = (x - pack[f'{mode}_mean']) / pack[f'{mode}_scale']
    weights = [pack[f'{mode}_{i}'] for i in range(6)]
    return softmax(logits(data, weights) / pack[f'{mode}_temperature'])


def confusion(y, predicted):
    result = np.zeros((len(CLASSES), len(CLASSES)), dtype=int)
    np.add.at(result, (y, predicted), 1)
    return result


def summarize(matrix):
    true = matrix.diagonal()
    support = matrix.sum(axis=1)
    precision = true / np.maximum(matrix.sum(axis=0), 1)
    recall = true / np.maximum(support, 1)
    f1 = 2 * true / np.maximum(support + matrix.sum(axis=0), 1)
    return {'macro_f1': float(f1.mean()), 'accuracy': float(true.sum() / support.sum()),
            'balanced_accuracy': float(recall.mean()), 'weighted_f1': float(np.dot(support, f1) / support.sum()),
            'class_metrics': [{'class': LABELS[index], 'precision': float(precision[index]),
                               'recall': float(recall[index]), 'f1': float(f1[index]), 'support': int(support[index])}
                              for index in range(len(CLASSES))], 'confusion': matrix.tolist()}
