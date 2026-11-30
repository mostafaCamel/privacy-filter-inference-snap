# Privacy Filter Model Files

This directory should contain the ONNX-converted Privacy Filter model files from HuggingFace:
https://huggingface.co/openai/privacy-filter

## Files needed:
- model.onnx (or model_quantized.onnx for quantized version)
- config.json
- tokenizer.json
- special_tokens_map.json

## Download instructions:

```bash
# Using huggingface-hub CLI
huggingface-cli download openai/privacy-filter \
  model.onnx config.json tokenizer.json special_tokens_map.json \
  --local-dir ./components/privacy-filter-model/model/
```

Or download from: https://huggingface.co/openai/privacy-filter/tree/main
