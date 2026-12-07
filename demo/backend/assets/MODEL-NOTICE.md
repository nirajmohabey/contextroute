# MiniLM model files

The Sentence Transformers project publishes `sentence-transformers/all-MiniLM-L6-v2` under Apache License 2.0. The accompanying license is in `LICENSE-Apache-2.0.txt`.

The bundled tokenizer and CPU-quantized ONNX encoder are unmodified upstream files from [revision 1110a243](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41).

| Bundled file | Upstream file | SHA-256 |
| --- | --- | --- |
| encoder.onnx | onnx/model_quint8_avx2.onnx | b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21 |
| tokenizer.json | tokenizer.json | be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 |

Corpus vectors come from the original full-precision encoder. Rebuild the index, intent classifier, and BM25 module from the repository root with `python demo/tools/build_index.py` in the main project's Python environment.

The answer relevance check uses the Apache-2.0-licensed [MS MARCO MiniLM-L6-v2 cross-encoder, revision 233902d2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a). Its CPU-quantized ONNX model and paired-text tokenizer are unmodified.

| Bundled file | Upstream file | SHA-256 |
| --- | --- | --- |
| relevance.onnx | onnx/model_quint8_avx2.onnx | c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9 |
| relevance-tokenizer.json | tokenizer.json | d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66 |
