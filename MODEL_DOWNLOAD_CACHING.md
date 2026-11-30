# Model Download Caching Strategy

## Overview

The Privacy Filter model (2.8+ GB) is downloaded from HuggingFace Hub during the build process. Without caching, this ~40-50 minute download occurs every build, even if the same version already exists locally.

This guide explains how to cache model downloads across builds to save time and bandwidth.

---

## Understanding the Problem

### Current Build Flow (Without Caching)

```
snapcraft build (attempt 1)
  ├─ Download model from HF (40-50 min) ✗ slow
  └─ Build snap

snapcraft build (attempt 2 - same version)
  ├─ Download model from HF (40-50 min) ✗ slow again!
  └─ Build snap
```

### Desired Build Flow (With Caching)

```
snapcraft build (attempt 1)
  ├─ Cache miss: Download model from HF (40-50 min)
  ├─ Store in cache directory
  └─ Build snap

snapcraft build (attempt 2 - same version)
  ├─ Cache hit: Use cached model ✓ instant
  └─ Build snap
```

---

## Solution 1: HuggingFace Hub Local Cache (Recommended)

### How It Works

HuggingFace Hub CLI automatically caches downloads in `~/.cache/huggingface/hub/`.

```bash
# First run: Downloads and caches
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/
  
# Second run: Uses cache automatically ✓ Fast
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/
```

### Cache Location

```
~/.cache/huggingface/hub/
├── models--openai--privacy-filter/
│   ├── snapshots/
│   │   └── <revision_hash>/
│   │       ├── model.safetensors
│   │       ├── config.json
│   │       ├── tokenizer.json
│   │       └── ...
│   └── refs/
│       └── main -> ../snapshots/<revision_hash>/
```

### Enabling Download Caching in snapcraft

**Before building, ensure HuggingFace CLI is installed:**

```bash
# Install HuggingFace CLI using official installer
curl -LsSf https://hf.co/cli/install.sh | bash

# Verify cache will be used
export HF_HOME=~/.cache/huggingface
huggingface-cli scan-cache  # View cached models
```

**When building, the cache directory is automatically used:**

```bash
# Cache is used automatically if available
snapcraft --destructive-mode

# Or explicitly set cache home (optional)
HF_HOME=~/.cache/huggingface snapcraft --destructive-mode
```

### How to Trigger Download with Cache

**Script: `download_model.sh`** (optional, explicit approach)

```bash
#!/bin/bash -eux
# Script to download and cache Privacy Filter model

export HF_HOME="${HF_HOME:=$HOME/.cache/huggingface}"
export HF_HUB_DOWNLOAD_TIMEOUT=600  # 10-minute timeout

HF_MODEL="openai/privacy-filter"
HF_REVISION="${HF_REVISION:=main}"
LOCAL_DIR="components/privacy-filter-model/model"

# Create local directory
mkdir -p "$LOCAL_DIR"

echo "📥 Downloading Privacy Filter model..."
echo "   Repository: https://huggingface.co/$HF_MODEL"
echo "   Revision: $HF_REVISION"
echo "   Cache dir: $HF_HOME"
echo "   Local dir: $LOCAL_DIR"
echo ""

# Download with cache support
huggingface-cli download "$HF_MODEL" \
  --revision "$HF_REVISION" \
  --local-dir "$LOCAL_DIR" \
  --resume-download \
  --cache-dir "$HF_HOME"

echo ""
echo "✅ Download complete!"

# Create version tracking file
cat > "$LOCAL_DIR/VERSION_INFO.txt" << EOF
Privacy Filter Model - Downloaded $(date -u +"%Y-%m-%d %H:%M:%S UTC")
Repository: https://huggingface.co/$HF_MODEL
Revision: $HF_REVISION
Cache Directory: $HF_HOME

Download again with:
  HF_HOME=$HF_HOME huggingface-cli download $HF_MODEL --revision $HF_REVISION --local-dir $LOCAL_DIR

Cache Statistics:
EOF

huggingface-cli scan-cache >> "$LOCAL_DIR/VERSION_INFO.txt" 2>&1 || true

cat "$LOCAL_DIR/VERSION_INFO.txt"
```

**Run before building:**

```bash
bash download_model.sh
snapcraft --destructive-mode
```

---

## Solution 2: Manual Cache Directory

If you want explicit control over the cache location (e.g., on a fast SSD):

### Setup Custom Cache

```bash
# 1. Create cache directory on fast storage
export MODEL_CACHE="/mnt/fast_ssd/huggingface_cache"
mkdir -p "$MODEL_CACHE"

# 2. Download to cache
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/ \
  --cache-dir "$MODEL_CACHE"

# 3. Set environment for future builds
export HF_HOME="$MODEL_CACHE"
snapcraft --destructive-mode
```

### Persist the Cache Location

Create `.env` file in repo root:

```bash
# .env
export HF_HOME="/path/to/fast/storage/huggingface_cache"
export HF_HUB_DOWNLOAD_TIMEOUT=600
```

**Before building:**

```bash
source .env
bash download_model.sh
snapcraft --destructive-mode
```

---

## Solution 3: Pre-Downloaded Tarball (CI/CD)

For CI/CD pipelines, pre-download and cache as a tarball:

### Create Cache Tarball

```bash
# Step 1: Download model once
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# Step 2: Create tarball
tar -czf privacy-filter-model-main.tar.gz \
  components/privacy-filter-model/model/

# Step 3: Store in CI cache directory or object storage
# (GitHub Actions, GitLab CI, AWS S3, etc.)
```

### Restore from Cache Tarball

```bash
# CI/CD: Extract from cache before building
if [ -f privacy-filter-model-main.tar.gz ]; then
  echo "Restoring model from cache..."
  tar -xzf privacy-filter-model-main.tar.gz
else
  echo "Downloading model (first time)..."
  bash download_model.sh
  tar -czf privacy-filter-model-main.tar.gz \
    components/privacy-filter-model/model/
fi

snapcraft --destructive-mode
```

---

## Solution 4: Container Image with Cached Model

For teams using Docker/Podman, pre-build an image with cached model:

### Dockerfile with Model Cache

```dockerfile
FROM ubuntu:24.04

# Install dependencies
RUN apt-get update && apt-get install -y \
    snapcraft \
    curl

# Install HuggingFace CLI
RUN curl -LsSf https://hf.co/cli/install.sh | bash

# Pre-download model
RUN huggingface-cli download openai/privacy-filter \
    --revision main \
    --local-dir /workspace/components/privacy-filter-model/model/

# Copy repo
COPY . /workspace/

WORKDIR /workspace

# Build snap
CMD ["snapcraft", "--destructive-mode"]
```

**Build and use:**

```bash
docker build -t privacy-filter-builder .
docker run -v /path/to/output:/workspace/build \
  privacy-filter-builder
```

---

## Solution 5: Snapcraft Cache Directories (--cache-dir)

Snapcraft v9.2+ supports project cache:

```bash
# Create snap-specific cache
mkdir -p ~/.snap/cache/privacy-filter-model

# Use during build
snapcraft --destructive-mode \
  --cache-dir ~/.snap/cache/privacy-filter-model
```

However, Snapcraft's built-in cache doesn't directly support HuggingFace Hub. Use **Solution 1 (HF_HOME)** in combination for best results.

---

## Recommended Setup

### For Local Development

**Step 1: Initial Setup (One Time)**

```bash
# Install HuggingFace CLI using official installer
curl -LsSf https://hf.co/cli/install.sh | bash

# Download model (creates cache automatically)
bash download_model.sh

# Or manually
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/
```

**Step 2: Subsequent Builds (Cache Used Automatically)**

```bash
# Cache is automatically used if available
snapcraft --destructive-mode
```

**Cache automatically updated if:**
- Different revision requested
- Files modified in repository

### For CI/CD Pipeline

**GitHub Actions Example:**

```yaml
name: Build Privacy Filter Snap

on: [push]

jobs:
  build:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v3
      
      # Cache HuggingFace model downloads
      - name: Cache HuggingFace Hub
        uses: actions/cache@v3
        with:
          path: ~/.cache/huggingface/hub/
          key: hf-privacy-filter-${{ hashFiles('**/.github/**') }}
          restore-keys: hf-privacy-filter-
      
      # Install dependencies
      - name: Install dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y snapcraft curl
          curl -LsSf https://hf.co/cli/install.sh | bash
      
      # Download model (uses cache if available)
      - name: Download model
        run: bash download_model.sh
      
      # Build snap
      - name: Build snap
        run: snapcraft --destructive-mode
      
      # Upload artifact
      - name: Upload snap
        uses: actions/upload-artifact@v3
        with:
          name: privacy-filter-snap
          path: privacy-filter*.snap
```

**GitLab CI Example:**

```yaml
stages:
  - build

build_snap:
  stage: build
  image: ubuntu:24.04
  
  cache:
    paths:
      - ~/.cache/huggingface/hub/
  
  before_script:
    - apt-get update && apt-get install -y snapcraft curl
    - curl -LsSf https://hf.co/cli/install.sh | bash
  
  script:
    - bash download_model.sh
    - snapcraft --destructive-mode
  
  artifacts:
    paths:
      - "*.snap"
    expire_in: 7 days
```

---

## Verifying Cache Usage

### Check Cache Contents

```bash
# View cached models
huggingface-cli scan-cache

# Output example:
# 📦 HuggingFace hub cache: /home/user/.cache/huggingface/hub
# 📂 Repo: models/openai/privacy-filter
# 📂 Revisions: 1 (main: sha256:abc123...)
# 💾 Disk usage: 2.8 GB
```

### Monitor Download Speed

**Without cache (first run):**

```bash
time huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# Real: 45m12s
# User: 5m33s
# Sys: 12m18s
```

**With cache (subsequent runs):**

```bash
time huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# Real: 0m2s ✓ 1000x faster!
# User: 0m1s
# Sys: 0m0.5s
```

---

## Cache Invalidation

### When Does Cache Update?

The cache automatically updates when:

1. **Different revision requested**
   ```bash
   huggingface-cli download openai/privacy-filter \
     --revision 7ffa9a0  # Different commit
   ```

2. **Files modified in repository**
   - If model files are updated upstream, cache detects this

3. **Cache manually cleared**
   ```bash
   huggingface-cli delete-cache
   
   # Or specific model
   rm -rf ~/.cache/huggingface/hub/models--openai--privacy-filter/
   ```

### Force Fresh Download

```bash
# Bypass cache (always download)
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/ \
  --force-download

# Or clear cache first
rm -rf ~/.cache/huggingface/hub/models--openai--privacy-filter/
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/
```

---

## Troubleshooting

### Cache Not Being Used

**Symptom:** Model re-downloads every time

**Solution:**

```bash
# 1. Check HF_HOME is set correctly
echo $HF_HOME

# 2. Verify cache exists
ls -la ~/.cache/huggingface/hub/

# 3. If not set, explicitly configure
export HF_HOME=~/.cache/huggingface
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# 4. Check permissions
chmod -R 755 ~/.cache/huggingface/
```

### "Downloaded" But Files Not in Local Directory

**Symptom:** `huggingface-cli` runs but files not in `components/privacy-filter-model/model/`

**Solution:**

```bash
# 1. Check if download was symlinked (in cache, not copied)
ls -la components/privacy-filter-model/model/
# If files are symlinks, copy instead:
cp -r ~/.cache/huggingface/hub/models--openai--privacy-filter/snapshots/*/files/* \
  components/privacy-filter-model/model/

# 2. Or ensure copy happens during build
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/ \
  --local-dir-use-symlinks false  # Force copy, not symlink
```

### Download Timeout

**Symptom:** "Download timeout" error on large files

**Solution:**

```bash
# Increase timeout (seconds)
export HF_HUB_DOWNLOAD_TIMEOUT=1200  # 20 minutes

huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/

# Or enable resume
huggingface-cli download openai/privacy-filter \
  --revision main \
  --local-dir components/privacy-filter-model/model/ \
  --resume-download
```

---

## Performance Comparison

### Build Time Breakdown (With/Without Cache)

| Operation | Without Cache | With Cache | Savings |
|-----------|---------------|-----------|---------|
| Model download | 45-50 min | 2 sec | **1350x faster** |
| Model staging | 5-10 min | 5-10 min | — |
| Snap build | 10-15 min | 10-15 min | — |
| **Total build time** | **60-75 min** | **20-30 min** | **50-60% faster** |

### Bandwidth Savings

| Scenario | Downloads | Bandwidth |
|----------|-----------|-----------|
| 1st build | 1× | 2.8 GB |
| 2nd build (same version, no cache) | 1× | 2.8 GB |
| 2nd build (same version, with cache) | — | 0 KB |
| 10 builds in CI/CD (no cache) | 10× | 28 GB |
| 10 builds in CI/CD (with cache) | 1× | 2.8 GB |

---

## Best Practices

1. ✅ **Always use HF cache** (enabled by default in Solution 1)
2. ✅ **Document model version** (via VERSION_INFO.txt)
3. ✅ **Pin revision in CI/CD** (avoid accidental upgrades)
4. ✅ **Monitor cache disk usage** (can grow large)
5. ✅ **Clear cache periodically** (old versions accumulate)
6. ❌ **Don't commit model files** (too large for Git)
7. ❌ **Don't rely on network** (assume downloads may fail)

---

## Summary

| Solution | Speed | Setup | Complexity | Use Case |
|----------|-------|-------|-----------|----------|
| Solution 1: HF Hub Cache | ⭐⭐⭐⭐⭐ | Easy | Low | **Recommended** (local dev) |
| Solution 2: Custom Cache | ⭐⭐⭐⭐⭐ | Medium | Low | Fast storage needed |
| Solution 3: Tarball | ⭐⭐⭐⭐ | Medium | Medium | CI/CD pipelines |
| Solution 4: Docker | ⭐⭐⭐⭐ | Hard | High | Team sharing |
| Solution 5: Snap Cache | ⭐⭐⭐ | Easy | Low | Snapcraft-native |

**For most users: Use Solution 1 + GitHub Actions caching (CI/CD).**

