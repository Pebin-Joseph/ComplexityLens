"""Precompute CodeBERT vectors for an unchanged upstream JSONL file."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from encoder import Encoder, MAX_TOKENS, REVISION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--encoder', type=Path, default=Path(__file__).parent / 'models')
    parser.add_argument('--threads', type=int, default=6)
    args = parser.parse_args()
    raw = args.dataset.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    encoder = Encoder(args.encoder, args.threads)
    sequences = encoder.tokens([row['src'] for row in rows])
    lengths = np.array([len(ids) for ids in sequences])
    order = sorted(np.flatnonzero(lengths <= MAX_TOKENS), key=lambda i: lengths[i])
    vectors = np.zeros((len(rows), 768), dtype=np.float32)
    start = time.perf_counter()
    offset = 0
    while offset < len(order):
        batch = order[offset:offset + 12]
        vectors[batch] = encoder.embed([sequences[i] for i in batch])
        offset += len(batch)
        if offset <= 12 or offset % 240 == 0 or offset == len(order):
            print(f'{offset}/{len(order)} embeddings after {time.perf_counter() - start:.1f}s', flush=True)
    np.savez_compressed(args.cache, embeddings=vectors, lengths=lengths,
                        sha256=hashlib.sha256(raw).hexdigest(), revision=REVISION)


if __name__ == '__main__':
    main()
