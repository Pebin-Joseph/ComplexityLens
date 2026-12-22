"""Frozen, quantized CodeBERT with length-aware batching and mean pooling."""

from __future__ import annotations

import os
from pathlib import Path

REVISION = 'a3bd68431310dbfdcf5dd0bae883cc6983415d81'
MAX_TOKENS = 512


class TokenLimit(ValueError):
    def __init__(self, count: int):
        self.count = count
        super().__init__(f'CodeBERT received {count} tokens. Select a smaller function (maximum {MAX_TOKENS}, including special tokens).')


class Encoder:
    def __init__(self, folder: Path, threads: int = 4):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
        self.tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.pad = self.tokenizer.token_to_id('<pad>')
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.add_session_config_entry('session.intra_op.allow_spinning', '0')
        # Interactive requests vary in length and run serially. Release temporary
        # inference buffers instead of retaining an arena sized for the longest run.
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(folder / 'encoder.onnx'), options, providers=['CPUExecutionProvider'])
        self.inputs = {entry.name: entry.type for entry in self.session.get_inputs()}

    def tokens(self, sources: list[str]):
        return [item.ids for item in self.tokenizer.encode_batch(sources)]

    def embed(self, token_ids: list[list[int]]) -> np.ndarray:
        import numpy as np
        width = max(map(len, token_ids))
        if width > MAX_TOKENS:
            raise TokenLimit(width)
        ids = np.full((len(token_ids), width), self.pad, dtype=np.int64)
        mask = np.zeros_like(ids)
        for index, sequence in enumerate(token_ids):
            ids[index, :len(sequence)] = sequence
            mask[index, :len(sequence)] = 1
        available = {'input_ids': ids, 'attention_mask': mask}
        if 'token_type_ids' in self.inputs:
            available['token_type_ids'] = np.zeros_like(ids)
        feeds = {name: available[name].astype(np.int32) if kind == 'tensor(int32)' else available[name]
                 for name, kind in self.inputs.items()}
        hidden = self.session.run(['last_hidden_state'], feeds)[0]
        # Padding is always on the right. Reduce just the valid prefix without
        # allocating a float64 copy of the entire hidden-state tensor.
        pooled = np.empty((len(token_ids), hidden.shape[-1]), dtype=np.float32)
        for index, sequence in enumerate(token_ids):
            pooled[index] = hidden[index, :len(sequence)].mean(axis=0, dtype=np.float64)
        return pooled
