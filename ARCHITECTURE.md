# Architecture Overview

This document describes the technical architecture of the Privacy Filter Inference Snap.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Privacy Filter Snap                       │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌────────────────────────────────────────────────────────┐  │
│  │                   CLI Interface                        │  │
│  │  (modelctl - via canonical/inference-snaps-cli)       │  │
│  │  - Hardware detection                                  │  │
│  │  - Engine selection                                    │  │
│  │  - Configuration management                            │  │
│  └────────────────────────────────────────────────────────┘  │
│                              ↑                                 │
│                              │                                 │
│  ┌────────────────────────────────────────────────────────┐  │
│  │               Orchestration Layer                      │  │
│  │  (scripts/server.sh)                                   │  │
│  │  - Engine selector                                     │  │
│  │  - Component loader                                    │  │
│  └────────────────────────────────────────────────────────┘  │
│                              ↑                                 │
│         ┌────────────────────┼────────────────────┐           │
│         │                    │                    │           │
│  ┌──────▼────────┐  ┌──────▼────────┐  ┌───────▼─────┐      │
│  │  generic-cpu  │  │  nvidia-gpu   │  │  (future)   │      │
│  │   Engine      │  │   Engine      │  │  arm64-cpu  │      │
│  │  (component)  │  │  (component)  │  │  (component)│      │
│  └───────────────┘  └────────────────┘  └─────────────┘      │
│         ↑                   ↑                     ↑            │
│         │                   │                     │            │
│  ┌──────┴─────────────────┐ │ ┌─────────────────┐             │
│  │                        ↓ │ ↓                 │             │
│  │  ┌────────────────────────────────────────┐ │             │
│  │  │     ONNX Runtime Component             │ │             │
│  │  │  - FastAPI/Uvicorn server             │ │             │
│  │  │  - ONNX Runtime inference engine      │ │             │
│  │  │  - Transformers pipeline              │ │             │
│  │  │  - OpenAI-compatible API               │ │             │
│  │  └────────────────────────────────────────┘ │             │
│  │                        ↑                    │             │
│  └────────────────────────┼────────────────────┘             │
│                           │                                   │
│  ┌────────────────────────▼──────────────────────────┐       │
│  │      Privacy Filter Model Component              │       │
│  │  - model.safetensors (or .onnx)                  │       │
│  │  - config.json                                   │       │
│  │  - tokenizer.json                                │       │
│  │  - special_tokens_map.json                        │       │
│  └───────────────────────────────────────────────────┘       │
│                                                               │
└─────────────────────────────────────────────────────────────┘
                              │
                              ↓
        ┌───────────────────────────────────────┐
        │  OpenAI-Compatible API                │
        │  http://localhost:9090/v1              │
        │  - /models                             │
        │  - /token-classification               │
        │  - /health                             │
        └───────────────────────────────────────┘
```

## Component Details

### 1. Snap Structure

```yaml
privacy-filter/
├── Parts:
│   ├── cli: canonical/inference-snaps-cli (Go)
│   ├── onnx-dependencies: Python + ML packages
│   ├── component-local-files: Directory dump
│   ├── engines: Engine configurations
│   ├── scripts: Server orchestration
│   └── privacy-filter-license: License files
│
├── Apps:
│   ├── privacy-filter: CLI interface (modelctl)
│   └── server: Background daemon
│
└── Hooks:
    └── install: Auto-setup on installation
```

### 2. Components

**privacy-filter-model**
- Type: Standard snap component
- Size: ~2.8GB
- Contents:
  - Model weights (safetensors/ONNX format)
  - Tokenizer and configuration
  - Independently versioned

**onnx-runtime**
- Type: Standard snap component
- Contents:
  - ONNX Runtime binaries
  - FastAPI + Uvicorn
  - Transformers library
  - Python dependencies

### 3. Engines

An engine is a combination of:
- **Runtime**: Which inference framework (ONNX Runtime, llama.cpp, etc.)
- **Model**: Which model weights to use
- **Hardware Target**: CPU, GPU, specific architecture
- **Configuration**: Default settings for that hardware

**Example: generic-cpu**
```yaml
name: generic-cpu
devices:
  - type: cpu
    architecture: amd64
    memory: 2G
components:
  - onnx-runtime
  - privacy-filter-model
```

### 4. Inference Flow

```
Client Request
    ↓
OpenAI API Endpoint (/v1/token-classification)
    ↓
FastAPI Route Handler
    ↓
Transformers Pipeline
    ↓
ONNX Runtime
    ↓
Privacy Filter Model Inference
    ↓
Span Decoding (Viterbi)
    ↓
JSON Response with PII entities
    ↓
Client Response
```

## Data Flow

### Startup Sequence

```
1. Snap installed with components
   ↓
2. install hook runs
   - Sets default configuration (port, etc.)
   - Detects hardware
   - Selects best engine (via modelctl)
   ↓
3. Server daemon starts
   - Loads scripts/server.sh
   - Determines selected engine
   - Runs modelctl run with engine server script
   ↓
4. Engine server script executes
   - Sources environment from component.yaml files
   - Starts ONNX Runtime server
   - Loads model and tokenizer
   - Listens on configured port
   ↓
5. Ready for inference requests
```

### Inference Request Flow

```
HTTP POST /v1/token-classification
  with { "text": "...", "aggregation_strategy": "simple" }
    ↓
FastAPI validates request
    ↓
Tokenize text using transformers.AutoTokenizer
    ↓
Run through ONNX Runtime model
    ↓
Get logits for each token
    ↓
Apply Viterbi decoding for valid spans
    ↓
Aggregate tokens into entities
    ↓
Return JSON: [
      {"entity_group": "private_email", "word": "...", "score": 0.99},
      ...
    ]
```

## Security Model

### Snap Confinement

The snap runs in `strict` confinement with explicit plugs:

```yaml
plugs:
  - hardware-observe      # Detect CPU/GPU capabilities
  - opengl               # GPU support
  - network-bind         # Listen on network
  - home                 # (Optional) Access home directory
  - removable-media      # (Optional) Access external storage
```

### Data Privacy

- **Model runs locally**: No data sent to external services
- **On-premises inference**: Full control over data
- **Model weights**: Apache 2.0 licensed, safe to use commercially
- **No telemetry**: Snap doesn't report usage or model outputs

## Performance Characteristics

### Model Properties

| Property | Value |
|----------|-------|
| Parameters | 1.5B total, 50M active |
| Context Window | 128,000 tokens |
| Input Formats | Text (UTF-8) |
| Output Categories | 8 PII types + background |
| Output Shape | Per-token logits: [seq_len, 33 classes] |

### Inference Performance (Approximate)

| Metric | CPU (1-2 cores) | GPU (NVIDIA) |
|--------|-----------------|--------------|
| Throughput | 10-50 tokens/sec | 500+ tokens/sec |
| Latency (100 tokens) | 2-5 seconds | 100-200ms |
| Memory | 1-2GB | 2-4GB VRAM |

### Hardware Requirements

**Minimum** (CPU-only):
- 2GB RAM
- 2 CPU cores
- 5GB disk space

**Recommended** (CPU):
- 8GB RAM
- 4+ CPU cores
- 10GB disk space

**Optimal** (GPU):
- 4GB VRAM (NVIDIA)
- 8GB+ RAM
- 10GB disk space

## Extensibility

### Adding New Engines

1. Create `engines/<engine-name>/engine.yaml`
2. Create `engines/<engine-name>/server` script
3. Update `snap/snapcraft.yaml` to reference components

### Adding GPU Support

```yaml
engines:
  nvidia-gpu:
    devices:
      - type: gpu
        vendor: nvidia
        memory: 4G
    components:
      - onnx-runtime-gpu  # GPU-optimized runtime
      - privacy-filter-model
```

### Adding Model Variants

1. Create `components/privacy-filter-<variant>/` directory
2. Add model files and `component.yaml`
3. Create engine that uses new component

### Runtime Flexibility

- **Model source**: Can download from HuggingFace at build time or runtime
- **ONNX conversion**: Can auto-convert safetensors to ONNX format
- **Quantization**: Support for quantized model variants
- **Multi-model**: Can serve multiple models in parallel (future)

## Deployment Scenarios

### Scenario 1: Development Machine
```
System: Ubuntu 24.04 laptop
Components: CPU only
Engine: generic-cpu
Snap Mode: devmode
Port: 9090 (localhost)
Use: Local testing and development
```

### Scenario 2: Production Server
```
System: Ubuntu 24.04 server
Components: CPU-optimized
Engine: generic-cpu or server-optimized variant
Snap Mode: strict
Port: 9090 (network accessible)
Use: Data sanitization pipeline
```

### Scenario 3: GPU Workstation
```
System: Ubuntu 24.04 with NVIDIA GPU
Components: GPU runtime
Engine: nvidia-gpu
Snap Mode: strict
Port: 9090
Use: High-throughput batch processing
```

## Related Technologies

| Component | Purpose | Link |
|-----------|---------|------|
| ONNX | Model format & runtime | https://onnx.ai |
| Transformers | Model pipeline | https://huggingface.co/transformers/ |
| FastAPI | Web framework | https://fastapi.tiangolo.com |
| Snapcraft | Packaging | https://snapcraft.io |
| modelctl | Inference CLI | https://github.com/canonical/inference-snaps-cli |

## Future Enhancements

- [ ] ARM64 engine support
- [ ] Multiple GPU support
- [ ] Model quantization variants
- [ ] Batch inference optimization
- [ ] WebSocket support for streaming
- [ ] Multi-model routing
- [ ] Hardware auto-scaling
- [ ] Performance profiling tools

---

For more details, see:
- [README.md](README.md) - User guide
- [BUILD.md](BUILD.md) - Build instructions
- [DEVELOP.md](DEVELOP.md) - Development guide
