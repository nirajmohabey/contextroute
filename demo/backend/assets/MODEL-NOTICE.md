# MiniLM model files

The Sentence Transformers project publishes `sentence-transformers/all-MiniLM-L6-v2` under Apache License 2.0. The accompanying license is in `LICENSE-Apache-2.0.txt`.

The bundled tokenizer and CPU-quantized ONNX encoder are unmodified upstream files from [revision 1110a243](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41).

| Bundled file | Upstream file | SHA-256 |
| --- | --- | --- |
| encoder.onnx | onnx/model_quint8_avx2.onnx | b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21 |
| tokenizer.json | tokenizer.json | be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 |

Corpus vectors come from the original full-precision encoder. Rebuild the index, intent classifier, and BM25 module from the repository root with `python demo/tools/build_index.py` in the main project's Python environment.
