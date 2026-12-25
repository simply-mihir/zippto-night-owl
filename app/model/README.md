# Zippto English phrase classifier

The public app runs a small encoder locally. It classifies a short service or metric phrase inside a question. A separate grammar identifies the reference population, location, assignment, time and breakdown. The classifier never writes SQL, chooses the denominator or supplies a numeric result.

## Model and training

- Derived from [Google BERT uncased L-2 H-128 A-2](https://huggingface.co/google/bert_uncased_L-2_H-128_A-2/tree/30b0a37ccaaa32f332884b96992754e246e48c5f), distributed under [Apache 2.0](LICENSE.txt). The included intent.bin is a modified checkpoint. Google did not train or validate this application.
- [Training script](../../src/zippto/train_language.py) checks SHA-256 digests before reading the pretrained weights and vocabulary. Both transformer blocks and the retained embeddings were updated with a new nine-way classification head. The tokenizer retains training wordpieces and 24 positions. The network uses approximate GELU. Export uses compressed float16 tensors. Inference uses NumPy float32 weights and disables pickle.
- 251 synthetic phrases × 12 contexts = 3,012 training examples. No identifiers, transactions, user prompts or numerical answers were used. Contexts are mechanical variations. Training used seven CPU epochs, seed 1729, AdamW, batches of 48 and gradient clipping at 1.0.
- Classes cover late, on-time, discounted, refunded, average order value, GMV, margin per order, repeat rate and unknown. Predictions need a score of at least 0.90, a valid slot type and matching business vocabulary. Scores are uncalibrated. A rejected proposal leaves the original wording for the deterministic parser. The UI displays accepted phrase mappings.
- Published weights SHA-256 is `cc253c09cbd9cb0367654eca999914b89e03910e4bf1c9bf69eb84dd367f1dfc`. Repeated training on other platforms can change floating-point results.

## Offline reproduction

Run from the repo root in a disposable checkout. The last training command replaces the local weights. Deployments use the published checkpoint without installing PyTorch.

```bash
uv venv --python 3.11 .venv-tune
uv pip install --python .venv-tune/bin/python torch==2.2.2 numpy==1.26.4 safetensors==0.5.3
mkdir -p data/bert
base=https://huggingface.co/google/bert_uncased_L-2_H-128_A-2/resolve/30b0a37ccaaa32f332884b96992754e246e48c5f
for file in vocab.txt model.safetensors; do
  curl -fLsS "$base/$file" -o "data/bert/$file"
done
PYTHONPATH=app:src .venv-tune/bin/python -m zippto.train_language data/bert
PYTHONPATH=app:src .venv/bin/python -m zippto.release
.venv/bin/python -m pytest -q tests/test_hybrid.py
```

## Evaluation and limits

[Hybrid tests](../../tests/test_hybrid.py) compare browser and DuckDB results against independent warehouse SQL. The first challenge used 78 distinct prompts and exposed a lost reference clause. The second used 56 new prompts after the correction. Both sets now serve as regression tests. They share templates and cannot estimate general English accuracy. At least 80 of the 134 cases must use learned interpretations in each engine.

[Phrase checks](../../tests/test_language_transfer.py) compare 48 supported phrases and 12 cases requiring abstention. None exactly match the 3,012 training strings. With the original checkpoint and guards at a0f6dca, 27 supported phrases were accepted correctly, 21 were skipped and two unsupported phrases were misclassified. With the revised checkpoint and guards, 44 supported phrases were accepted correctly, four were skipped and all 12 unsupported cases were rejected. This is a small development comparison of the whole phrase layer. It does not isolate the effect of retraining or estimate accuracy on arbitrary questions.

The model is intentionally narrow. It cannot infer unseen data, resolve every ambiguous sentence or understand arbitrary terminology. Unknown vocabulary, negative conditions, monetary definitions and unusual conjunctions need particular care. Review the displayed denominator. Use a complete question when a follow-up would replace multiple conditions. The aggregate history begins in week 9 for first observed purchases and two-period intersections.
