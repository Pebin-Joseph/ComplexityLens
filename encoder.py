"""Frozen, quantized CodeBERT with length-aware batching and mean pooling."""

import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

REVISION = 'a3bd68431310dbfdcf5dd0bae883cc6983415d81'
MAX_TOKENS = 512


class TokenLimit(ValueError):
    def __init__(self, count: int):
        self.count = count
        super().__init__(f'CodeBERT received {count} tokens. Select a smaller function (maximum {MAX_TOKENS}, including special tokens).')


class Encoder:
    def __init__(self, folder: Path, threads: int = 4):
        os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
        self.tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.pad = self.tokenizer.token_to_id('<pad>')
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.session = ort.InferenceSession(str(folder / 'encoder.onnx'), options, providers=['CPUExecutionProvider'])
        self.inputs = {entry.name: entry.type for entry in self.session.get_inputs()}

    def tokens(self, sources: list[str]):
        return [item.ids for item in self.tokenizer.encode_batch(sources)]

    def embed(self, token_ids: list[list[int]]) -> np.ndarray:
        width = max(map(len, token_ids))
        if width > MAX_TOKENS:
            raise TokenLimit(width)
        ids = np.full((len(token_ids), width), self.pad, dtype=np.int64)
        mask = np.zeros_like(ids)
        for index, sequence in enumerate(token_ids):
            ids[index, :len(sequence)] = sequence
            mask[index, :len(sequence)] = 1
        available = {'input_ids': ids, 'attention_mask': mask, 'token_type_ids': np.zeros_like(ids)}
        feeds = {name: available[name].astype(np.int32) if kind == 'tensor(int32)' else available[name]
                 for name, kind in self.inputs.items()}
        hidden = self.session.run(['last_hidden_state'], feeds)[0]
        return ((hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]).astype(np.float32)
