# HuggingFace Model Versioning & Downloads

## Overview

The Privacy Filter model is downloaded from HuggingFace Hub. Understanding versioning is critical for reproducible builds and dependency management.

## HuggingFace Repository Structure

### Model Repository
**URL**: https://huggingface.co/openai/privacy-filter

### Directory Structure Downloaded

```
components/privacy-filter-model/model/
├── model.safetensors          (2.8 GB) - Model weights
├── config.json                (3 KB)   - Model architecture config
├── tokenizer.json             (27.9 MB) - Tokenizer vocabulary
├── special_tokens_map.json    (234 B)   - Special token mappings
├── tokenizer_config.json      (234 B)   - Tokenizer configuration
├── viterbi_calibration.json   (1.1 KB) - Viterbi decoder config
├── original/                  - Original model format (optional)
│   └── model weights
└── onnx/                       - ONNX converted format (optional)
    └── model.onnx
```

## Version Control & Reproducibility

### Git Revision Tracking

HuggingFace downloads include revision information:

```bash
# Download with specific revision (default: main)
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# This creates a .gitattributes file containing:
# Large file storage pointers (Git LFS format)
```

### Snapcraft Integration

The download process in the snap:

```yaml
# In snap/snapcraft.yaml
parts:
  privacy-filter-model:
    type: standard
    summary: OpenAI Privacy Filter ONNX Model
    # Files manually placed in components/ directory
    # during build (not auto-downloaded to keep build portable)
```

## Download Versioning Methods

### Method 1: Latest (Default)

```bash
# Downloads latest main branch
huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model/model/

# Directory structure: model/
# Latest revision: main
```

### Method 2: Specific Git Revision

```bash
# Download specific commit hash
huggingface-cli download openai/privacy-filter \
  --revision 7ffa9a0 \
  --local-dir components/privacy-filter-model/model/

# This ensures exact version reproducibility
```

### Method 3: Version Tags (When Available)

```bash
# Download with version tag (if repo uses tags)
huggingface-cli download openai/privacy-filter \
  --revision v1.0 \
  --local-dir components/privacy-filter-model/model/
```

## Tracking Downloaded Versions

### Create Version Metadata File

The build script should create a `VERSION_INFO.txt` file:

```bash
#!/bin/bash
# Script: download_model.sh

HF_MODEL="openai/privacy-filter"
HF_REVISION="main"
LOCAL_DIR="components/privacy-filter-model/model"

# Download model
huggingface-cli download "$HF_MODEL" \
  --revision "$HF_REVISION" \
  --local-dir "$LOCAL_DIR"

# Create version info file
cat > "$LOCAL_DIR/VERSION_INFO.txt" << EOF
Privacy Filter Model Version Information
========================================
Downloaded: $(date -u +"%Y-%m-%d %H:%M:%S UTC")
Repository: https://huggingface.co/$HF_MODEL
Revision: $HF_REVISION
HF_HUB_VERSION: $(huggingface-cli --version)

Files Downloaded:
$(ls -lh "$LOCAL_DIR" | grep -v "^total" | awk '{print $9, "(" $5 ")"}')

Model Specifications:
- Architecture: Bidirectional token classifier
- Parameters: 1.5B total, 50M active
- Context Window: 128,000 tokens
- Output Classes: 33 (8 PII types + background)
- License: Apache 2.0

Build Reproducibility:
To reproduce this build, use:
  huggingface-cli download $HF_MODEL --revision $HF_REVISION --local-dir $LOCAL_DIR
EOF

# Display version info
cat "$LOCAL_DIR/VERSION_INFO.txt"
```

### Tracking in Snap

The snap should include the VERSION_INFO.txt:

```yaml
parts:
  model-version-info:
    plugin: dump
    source: components/privacy-filter-model/
    organize:
      "VERSION_INFO.txt": "model/VERSION_INFO.txt"
```

## Model File Sizes & Download Time

### Complete Model Package

| File | Size | Compression | Time (1Mbps) |
|------|------|-------------|--------------|
| model.safetensors | 2.8 GB | Yes (zstandard) | 37-50 min |
| tokenizer.json | 27.9 MB | No | 4-5 sec |
| config.json | 3 KB | No | <1 sec |
| special_tokens_map.json | 234 B | No | <1 sec |
| onnx/ (if converted) | 2.9 GB | Yes | 37-50 min |
| **Total** | **~2.8GB** | **Variable** | **40-50 min** |

### Optimizations

```bash
# Download only specific files (faster)
huggingface-cli download openai/privacy-filter \
  model.safetensors config.json tokenizer.json \
  --local-dir components/privacy-filter-model/model/

# Download with resume capability (for interrupted transfers)
huggingface-cli download openai/privacy-filter \
  --resume-download \
  --local-dir components/privacy-filter-model/model/

# Use ONNX quantized version if available (smaller)
huggingface-cli download openai/privacy-filter \
  --include "onnx/*.onnx" \
  --local-dir components/privacy-filter-model/model/onnx/
```

## Build Reproducibility Strategy

### Version Locking via Requirements File

Create `model-requirements.txt`:

```
# model-requirements.txt
# Privacy Filter Model Dependencies
#
# This file locks the exact model version for reproducible builds
# Update timestamp and revision as needed

HF_REPO=openai/privacy-filter
HF_REVISION=main  # Change to specific commit for reproducibility
HF_DOWNLOAD_DATE=2024-11-30
HF_HUB_VERSION=0.21.4

# File checksums for verification
# model.safetensors: sha256:abc123...
# config.json: sha256:def456...
# tokenizer.json: sha256:ghi789...

# Note: When reproducing, use:
# huggingface-cli download openai/privacy-filter --revision <exact_revision>
```

### Snapcraft Build Integration

```yaml
parts:
  download-privacy-filter:
    plugin: shell
    build-snaps:
      - python
    build-packages:
      - python3-pip
    build-steps:
      - pip install huggingface-hub
      - |
        huggingface-cli download openai/privacy-filter \
          --revision main \
          --local-dir model/
        
        # Create version tracking file
        cat > model/DOWNLOADED_AT.txt << 'EOF'
        Downloaded: $(date -u)
        Revision: $(git rev-parse --short HEAD 2>/dev/null || echo "unknown")
        Builder: Snapcraft
        EOF
```

## Version Tracking in Deployment

### Snap Metadata

```bash
# After snap installation, check included model version
sudo snap list privacy-filter

# Output: privacy-filter  1.0  <revision>  stable

# Check snap contents
sudo unsquashfs -l privacy-filter_1.0_amd64.snap | grep -A 5 "model/"
```

### Component Versioning

```yaml
# In snap/snapcraft.yaml
components:
  privacy-filter-model:
    type: standard
    summary: "OpenAI Privacy Filter (rev: main, downloaded: 2024-11-30)"
    description: |
      Pre-trained Privacy Filter model for PII detection
      
      Downloaded from: https://huggingface.co/openai/privacy-filter
      Model revision: main
      Download date: 2024-11-30
      File size: ~2.8GB
```

## Verifying Downloads

### Checksum Verification

```bash
# After download, verify file integrity
cd components/privacy-filter-model/model/

# Generate checksums
sha256sum model.safetensors config.json tokenizer.json > CHECKSUMS.txt

# Verify (later)
sha256sum -c CHECKSUMS.txt

# Keep checksums in git for reproducibility
# (Add CHECKSUMS.txt to .gitattributes for LFS tracking)
```

### Model Validation

```python
# validation_script.py
from transformers import AutoTokenizer, AutoModelForTokenClassification
import os

model_path = "components/privacy-filter-model/model"

# Verify model loads correctly
try:
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForTokenClassification.from_pretrained(model_path)
    print("✓ Model files valid and loadable")
except Exception as e:
    print(f"✗ Model validation failed: {e}")
    exit(1)

# Check model properties
print(f"Model config: {model.config}")
print(f"Number of parameters: {sum(p.numel() for p in model.parameters())}")
print(f"Model size: ~{os.path.getsize(os.path.join(model_path, 'model.safetensors')) / 1e9:.1f}GB")
```

## CI/CD Integration

### GitHub Actions Example

```yaml
# .github/workflows/build.yml
name: Build Privacy Filter Snap

on: [push, pull_request]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Download Model
        run: |
          pip install huggingface-hub
          huggingface-cli download openai/privacy-filter \
            --revision main \
            --local-dir components/privacy-filter-model/model/
          
          # Save version info
          echo "Model downloaded at: $(date)" > model-version.txt
          echo "Revision: $(cat .github/model-revision)" >> model-version.txt
      
      - name: Build Snap
        run: snapcraft
      
      - name: Upload Snap
        uses: actions/upload-artifact@v3
        with:
          name: privacy-filter-snap
          path: privacy-filter_*.snap
      
      - name: Save Model Version Info
        run: cp model-version.txt privacy-filter-model-info.txt
      
      - name: Upload Model Info
        uses: actions/upload-artifact@v3
        with:
          name: model-metadata
          path: privacy-filter-model-info.txt
```

## Update & Maintenance

### Checking for Model Updates

```bash
# Check if newer version available on HuggingFace
huggingface-cli scan-cache

# View commit history
# https://huggingface.co/openai/privacy-filter/commits/main

# To update to new version:
# 1. Download new revision
# 2. Update BUILD.md with new download instructions
# 3. Bump snap version
# 4. Rebuild snap
# 5. Test thoroughly
```

### Version Upgrade Path

```bash
# Document upgrade process
# In DEVELOP.md, add:
#
# ## Updating the Model
# 
# 1. Download new model version:
#    huggingface-cli download openai/privacy-filter \
#      --revision <NEW_REVISION> \
#      --local-dir components/privacy-filter-model/model/
#
# 2. Test with new model:
#    snapcraft && sudo snap install --dangerous privacy-filter_*.snap
#
# 3. Run validation tests
# 4. Update VERSION_INFO.txt
# 5. Commit changes with new version bump
```

## References

- [HuggingFace Hub Documentation](https://huggingface.co/docs/hub/)
- [huggingface-cli Reference](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Privacy Filter Repository](https://huggingface.co/openai/privacy-filter)
- [Transformers Model Loading](https://huggingface.co/docs/transformers/model_doc/auto)

---

**Key Takeaway**: Always track the HuggingFace revision and download date for reproducible builds. Use specific commit hashes for production releases.
