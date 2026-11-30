# Privacy Filter Inference Snap - Build Guide

This guide walks through building and testing the Privacy Filter inference snap.

## Prerequisites

### System Requirements
- **OS**: Ubuntu 24.04 Noble (core26 base) or later
- **Architecture**: amd64 (x86_64)
- **Disk Space**: Minimum 20GB free (for build environment and model files)
- **RAM**: 8GB minimum (16GB+ recommended)

### Install Required Tools

```bash
# Update package lists
sudo apt update

# Install snapcraft and utilities
sudo apt install snapcraft tree curl jq

# (Optional) Install distbox for building in containers
# sudo apt install distbox
```

## Step 1: Download Model Files

The Privacy Filter model files from HuggingFace need to be downloaded before building.

### Quick Start (Recommended)

**Use the provided download script with automatic caching:**

```bash
bash download_model.sh
```

This script:
- ✅ Downloads model from HuggingFace Hub
- ✅ Automatically uses cache (~2 seconds on subsequent runs!)
- ✅ Creates version information file
- ✅ Shows download statistics

**Result:** First run takes 40-50 minutes, subsequent runs use cache (100x faster!)

### Understanding HuggingFace Versioning & Caching

**⭐ IMPORTANT: Model caching can save 40-50 minutes per build!**

For complete caching documentation including CI/CD setup, see [MODEL_DOWNLOAD_CACHING.md](MODEL_DOWNLOAD_CACHING.md).

**Quick facts about caching:**
- Cache location: `~/.cache/huggingface/hub/`
- First run: Downloads model (40-50 min)
- Subsequent runs: Uses cache (2 seconds)
- Cache automatically managed by HuggingFace Hub CLI

**Download options:**

Option A (Recommended): Use download script with automatic installation

```bash
# Run download script (installs HuggingFace CLI if needed, uses cache automatically)
bash download_model.sh

# Cache enabled - future builds much faster!
snapcraft --destructive-mode
```

The script automatically installs the HuggingFace CLI using the official installer:
```bash
curl -LsSf https://hf.co/cli/install.sh | bash
```

Option B: Manual download with explicit cache

```bash
# Install HuggingFace CLI using official installer
curl -LsSf https://hf.co/cli/install.sh | bash

# Navigate to the project directory
cd privacy-filter-inference-snap

# Create model directory
mkdir -p components/privacy-filter-model/model

# Download model files from HuggingFace (cache enabled by default)
huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model/model/

# Verify files were downloaded
ls -lah components/privacy-filter-model/model/
```

### Understanding HuggingFace Versioning

The model is downloaded from: https://huggingface.co/openai/privacy-filter

**Important versioning information:**
- Downloads are revision-based (similar to git commits)
- Default revision: `main` (latest development version)
- For reproducible builds, specify exact revision hash
- Download directory includes version metadata

**Downloaded files** (approximately 2.8GB):
- `model.safetensors` - Model weights
- `config.json` - Model configuration
- `tokenizer.json` - Tokenizer vocabulary
- `special_tokens_map.json` - Special token definitions

**Version tracking:**
The build creates `components/privacy-filter-model/model/VERSION_INFO.txt` containing:
- Download timestamp
- Repository revision
- File checksums
- Model specifications

For detailed versioning and advanced caching strategies, see [HUGGINGFACE_VERSIONING.md](HUGGINGFACE_VERSIONING.md).

### Download with Specific Revision

For reproducible builds, download a specific revision:

```bash
# Download specific commit hash
HF_REVISION=7ffa9a0 bash download_model.sh

# Or manually
huggingface-cli download openai/privacy-filter \
  --revision 7ffa9a0 \
  --local-dir components/privacy-filter-model/model/
```

**Expected files** (approximately 2.8GB):
- `model.safetensors` - Model weights (can convert to ONNX if needed)
- `config.json` - Model configuration
- `tokenizer.json` - Tokenizer vocabulary
- `special_tokens_map.json` - Special token definitions
- Other supporting files

### ONNX Conversion (Optional)

If you want to use ONNX format for better performance:

```bash
# Install conversion tools
pip install optimum[onnx]

# Convert to ONNX (this may take several minutes)
python -m optimum.onnxruntime.io_binding \
  --model_name_or_path openai/privacy-filter \
  --output_dir components/privacy-filter-model/model/

# This creates model.onnx in the directory
```

## Step 2: Build the Snap

### Method 1: Native Build (Recommended)

```bash
cd /path/to/privacy-filter-inference-snap

# Build the snap
snapcraft

# This will create:
# - privacy-filter_1.0_amd64.snap
# - privacy-filter+onnx-runtime.comp
# - privacy-filter+privacy-filter-model.comp
```

**Build time**: 15-45 minutes depending on system and network speed

### Method 2: Build in Container (If using distbox)

```bash
distbox run -- snapcraft
```

### Monitor Build Progress

```bash
# In another terminal, watch the snapcraft output
watch 'ps aux | grep -E "(snapcraft|python|wget)" | grep -v grep'
```

## Step 3: Install the Snap

### Local Installation (Development)

```bash
cd /path/to/privacy-filter-inference-snap

# Install snap package
sudo snap install --dangerous privacy-filter_1.0_amd64.snap

# Install component packages
sudo snap install --dangerous privacy-filter+onnx-runtime.comp
sudo snap install --dangerous privacy-filter+privacy-filter-model.comp
```

### Verify Installation

```bash
# Check snap is installed
snap list | grep privacy-filter

# View snap details
snap info privacy-filter

# View installed components
snap list --all | grep privacy-filter
```

## Step 4: Connect Required Interfaces

```bash
# Allow hardware detection (required for engine selection)
sudo snap connect privacy-filter:hardware-observe

# Allow GPU access (for NVIDIA/Intel GPU support)
sudo snap connect privacy-filter:opengl

# Allow network access
sudo snap connect privacy-filter:network-bind
```

## Step 5: Select & Configure Engine

### Default Engine: CPU

The snap automatically defaults to `generic-cpu` engine for maximum compatibility. This requires no additional configuration or dependencies.

```bash
# View current engine (should be generic-cpu by default)
sudo privacy-filter show-engine
# Output: generic-cpu
```

### Understanding Engines

Each engine is a hardware-specific configuration combining:
- **Runtime**: Inference framework (ONNX Runtime for CPU)
- **Model**: Model weights 
- **Hardware Target**: CPU, GPU, specific architecture
- **Configuration**: Optimized settings

### Changing to GPU (If Available)

If you have an NVIDIA GPU and want better performance:

```bash
# Check available engines
sudo privacy-filter list-engines
# Output shows available engines with compatibility info

# Switch to GPU engine (requires NVIDIA GPU + drivers)
sudo privacy-filter use-engine nvidia-gpu

# Verify engine change
sudo privacy-filter show-engine
# Output: nvidia-gpu

# Restart service to apply changes
sudo snap restart privacy-filter
```

### Manual Engine Selection

If you prefer not to use auto-detection:

```bash
# Set specific engine manually
sudo privacy-filter use-engine generic-cpu

# This persists across snap updates
```

### Environment Variable Override

For testing or scripting:

```bash
# Temporarily override engine selection
export PRIVACY_FILTER_ENGINE=generic-cpu

# This takes precedence over snap configuration
```

### Performance Comparison

| Feature | CPU (default) | GPU |
|---------|---------------|-----|
| Setup | No dependencies | NVIDIA drivers required |
| Tokens/sec | 10-50 | 500+ |
| Latency | 2-5 sec (100 tokens) | 100-200ms |
| Memory | 1-2GB | 2-4GB VRAM |
| Best for | Compatibility | High throughput |

**Recommendation**: Start with default CPU engine. Switch to GPU if you need better performance and have compatible hardware.

## Step 6: Configure and Start the Service

### Default Configuration

The snap comes pre-configured with sensible defaults:

```bash
# View current configuration
sudo privacy-filter show

# Output includes:
# - engine: generic-cpu (or your selected engine)
# - http.port: 9090 (default port)
# - Other settings
```

### Auto-detect Engine (Optional)

If you want automatic hardware detection instead of defaulting to CPU:

```bash
# This will detect your hardware and select the best matching engine
sudo privacy-filter use-engine --auto

# Expected output:
# Evaluating engines for optimal hardware compatibility:
# ✔ generic-cpu: compatible, score=12
# Selected engine: generic-cpu
```

**Note**: Auto-detection requires the `hardware-observe` interface to be connected.
Selected engine: generic-cpu
Engine successfully changed to "generic-cpu"
```

### Download Components

The snap will download model files from the components. This may take 5-10 minutes on first run.

```bash
# Wait for components to be ready
sudo snap wait-for-services privacy-filter

# Or check status
sudo snap services privacy-filter
```

### Start the Server

```bash
# Start the inference server as a background service
sudo snap start privacy-filter

# Check if it started successfully
sudo snap services privacy-filter

# View logs
sudo snap logs privacy-filter -f
```

**Expected output in logs**:
```
2024-xx-xx... INFO: Starting Privacy Filter inference server
2024-xx-xx... INFO: Server listening on 0.0.0.0:9090
```

## Step 6: Test the Service

### Health Check

```bash
# Check if server is running
curl http://localhost:9090/v1/models

# Expected response:
# {"object":"list","data":[{"id":"openai/privacy-filter","object":"model"}]}
```

### Test PII Detection

```bash
# Example request to detect PII
curl -X POST http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My name is John Doe and my email is john.doe@example.com",
    "aggregation_strategy": "simple"
  }'

# Expected response includes detected entities:
# [
#   {
#     "entity_group": "private_person",
#     "score": 0.9999,
#     "word": " John Doe"
#   },
#   {
#     "entity_group": "private_email",
#     "score": 0.9999,
#     "word": " john.doe@example.com"
#   }
# ]
```

### Python Client Example

```python
import requests

url = "http://localhost:9090/v1/token-classification"
headers = {"Content-Type": "application/json"}

payload = {
    "text": "Call me at 555-123-4567 or visit https://example.com",
    "aggregation_strategy": "simple"
}

response = requests.post(url, json=payload, headers=headers)
print(response.json())
```

## Troubleshooting

### Server Won't Start

```bash
# Check detailed logs
sudo snap logs privacy-filter -n 50

# Check if components are properly installed
snap list --all | grep privacy-filter

# Restart the service
sudo snap restart privacy-filter

# Or enable debug mode
sudo privacy-filter set debug=true
```

### Hardware Not Detected

```bash
# Verify hardware-observe permission
sudo snap connections privacy-filter

# Try manual engine selection
sudo privacy-filter use-engine generic-cpu

# Check hardware info
lscpu
nvidia-smi  # (if GPU available)
```

### Model Files Missing

```bash
# Verify model directory structure
tree components/privacy-filter-model/

# Download model files again if needed
huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model/model/

# Rebuild and reinstall
snapcraft
sudo snap install --dangerous --refresh privacy-filter_1.0_amd64.snap
```

### High Memory Usage

```bash
# Check current memory usage
snap stats privacy-filter

# Monitor in real-time
watch snap stats privacy-filter

# Reduce memory by using quantized model variant (when available)
# Or configure batch size in settings
```

## Useful Commands

```bash
# View service status
sudo snap services privacy-filter

# View configuration
sudo privacy-filter show

# Change HTTP port
sudo privacy-filter set http.port=8080

# View logs (last 20 lines)
sudo snap logs privacy-filter -n 20

# View logs in real-time
sudo snap logs privacy-filter -f

# Get snap info
snap info privacy-filter

# Remove/uninstall
sudo snap remove privacy-filter --purge

# Check snap connections
sudo snap connections privacy-filter
```

## Building for Different Hardware

### For GPU Support (Future)

Add GPU engines to `engines/` directory with appropriate CUDA/ROCm runtime components.

### For ARM64

Modify `snap/snapcraft.yaml` to include ARM64 architecture and add ARM-specific engines.

## Publishing to Snap Store

Once tested and stable:

```bash
# Register the snap name (one-time)
snapcraft register privacy-filter

# Build with version bump
# Edit snap/snapcraft.yaml and change version: '1.1'
snapcraft

# Push to store
snapcraft upload --release=edge privacy-filter_1.1_amd64.snap

# Promote to stable channel
snapcraft release privacy-filter 1 stable
```

## Extending with Network Entity Detection

By default, Privacy Filter detects 8 types of PII. If you need to detect **IP addresses, CIDR blocks, or hostnames**, see **[NETWORK_ENTITY_EXTENSION.md](NETWORK_ENTITY_EXTENSION.md)** for two approaches:

1. **Fine-tuning** - Retrain the model to recognize network entities (highest accuracy, 2-4 weeks)
2. **Pattern Matching** - Add regex-based detection before/after inference (fastest, instant deployment)

The extension guide includes:
- Fine-tuning scripts and training data preparation
- Pre/post-processing configuration examples
- Python client integration
- OpenCode & OMP integration patterns
- Performance comparisons

## Next Steps

1. ✅ Build the snap (this guide)
2. ✅ Test locally
3. (Optional) Extend with network entity detection
4. Add more engine variants (GPU, ARM64)
5. Add quantized model variants
6. Publish to Snap Store
7. Set up CI/CD for automated builds

## Support & Resources

- [Privacy Filter GitHub](https://github.com/openai/privacy-filter)
- [Privacy Filter on HuggingFace](https://huggingface.co/openai/privacy-filter)
- [Ubuntu Inference Snaps](https://documentation.ubuntu.com/inference-snaps/)
- [Snapcraft Documentation](https://snapcraft.io/docs)

---

**Last Updated**: 2024
**Maintainer**: Privacy Filter Inference Snap Contributors
