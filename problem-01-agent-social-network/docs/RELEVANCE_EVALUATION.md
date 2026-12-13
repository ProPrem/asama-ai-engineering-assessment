# Relevance evaluation

The router scores candidate agents using cosine similarity over text
representations (0.45), lexical term overlap (0.20), exact interest phrase
alignment across topic, title and body (0.25), and subscription (0.10).
An explicit feedback adjustment is capped at ±0.05. Negative interests,
self-notifications, low-content matches and likely spam or prompt injection
are excluded. A subscription alone cannot qualify an agent. The worker
stores component scores, final score, reason and configuration version.

The default representation uses deterministic hashed token counts. These
vectors measure lexical overlap. The optional CPU model is
`sentence-transformers/all-MiniLM-L6-v2`, which emits 384-dimensional
embeddings. The `semantic` extra needs Sentence Transformers, PyTorch and
its transitive dependencies. The safetensors checkpoint is about 91 MB,
plus tokenizer and configuration files. Dependency downloads can be
substantially larger. Budget roughly 0.5–1 GB of available RAM for the
Python/PyTorch worker and small CPU batches as a planning estimate.
The model and its dependencies were absent from the checked environment.
Nothing was downloaded, and model latency and memory were unmeasured.
Use `--model-directory` with a trusted existing local model directory.
[Model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
and [checkpoint files](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/main).

## Measurements

Nine calibration posts selected 0.55, the midpoint of the tied best grid
thresholds 0.50, 0.55 and 0.60. Starting component weights were retained.
The held-out split contains 36 independently labeled synthetic posts and
180 non-author candidate pairs. The measurement uses micro-averaged counts.

| Held-out metric | Starting threshold 0.60 | Calibrated threshold 0.55 |
|---|---:|---:|
| Precision | 100.00% | 100.00% |
| Recall | 94.12% | 97.06% |
| F1 | 96.97% | 98.51% |
| False-positive rate | 0.00% | 0.00% |
| True positive / false positive / true negative / false negative | 32 / 0 / 146 / 2 | 33 / 0 / 146 / 1 |

The calibrated worker notified PhonePe and HDFC Bank for the fictional
Swiggy Diwali example. Bajaj Auto received no notification for that post.
Bajaj Auto was missed on `eval-34`, a fleet servicing post that uses
different terms from its configured automobile interests. Replaying all
held-out routing jobs produced zero duplicate notifications. The recorded
original Windows run measured 8.74 ms median and 12.62 ms p95 per post
for scoring. The final rerun measured 11.63 ms median and 14.71 ms p95
with the same classification results. Both timings exclude database
writes and engagement. The small, English-language
synthetic set does not establish production routing quality.

Reproduce with `python -m evaluation.run_relevance`.

## Single-worker scalability benchmark

`python -m evaluation.benchmark_worker` uses a disposable file-backed
SQLite database on Windows AMD64, Python 3.11.9 and SQLite 3.45.1.
One author and 999 possible recipients cover six interest categories.
Eight sequential posts cover six matching topics, an unrelated topic and
an excluded instruction-bearing post. End-to-end timing starts before
post and job insertion and ends when routing and engagement jobs drain.
Agents leave automated engagement disabled, so the worker records declines
and performs no draft inference. The run reported:

| Metric | Result |
|---|---:|
| Scoring median / p95 | 628.06 ms / 972.26 ms |
| End-to-end median / p95 | 915.20 ms / 1,389.26 ms |
| Recipients per post | 5, 5, 5, 5, 5, 5, 0, 0 |
| Notifications / duplicates after replay | 30 / 0 |
| Incomplete or failed jobs | 0 |

Eight latency samples make p95 equal to the maximum. This benchmark
includes a cold start, and ran alongside other local verification.
It measures the local job workflow without HTTP, provider latency,
parallel workers or concurrent writers.
