# Development Setup Guide

This guide helps developers set up a local development environment for the Privacy Filter inference snap.

## Local Development Environment

### Prerequisites

```bash
# System packages
sudo apt update
sudo apt install -y \
  snapcraft \
  git \
  python3-pip \
  python3-venv \
  build-essential \
  jq \
  tree

# Python packages for development
pip install --user \
  huggingface-hub \
  torch \
  transformers \
  onnxruntime \
  onnx \
  optimum
```

### Clone and Setup

```bash
# Clone the repository
git clone https://github.com/mostafaCamel/privacy-filter-inference-snap.git
cd privacy-filter-inference-snap

# Create a virtual environment
python3 -m venv venv
source venv/bin/activate

# Install development dependencies
pip install -r requirements-dev.txt  # (if available)
```

## Project Structure

```
privacy-filter-inference-snap/
├── snap/
│   ├── snapcraft.yaml              # Main configuration
│   └── hooks/
│       └── install                 # Installation hook
├── components/
│   ├── onnx-runtime/              # Runtime component
│   │   ├── component.yaml
│   │   └── server                 # Server script
│   └── privacy-filter-model/      # Model component
│       ├── component.yaml
│       └── model/                 # Model files
├── engines/
│   └── generic-cpu/               # CPU engine
│       ├── engine.yaml            # Engine manifest
│       └── server                 # Engine entry point
├── scripts/
│   └── server.sh                  # Main orchestrator
├── README.md                       # Main documentation
├── BUILD.md                        # Build guide
└── DEVELOP.md                      # This file
```

## Making Changes

### Modifying Snapcraft Configuration

Edit `snap/snapcraft.yaml` to:
- Add new parts or plugins
- Adjust build parameters
- Add new apps or services
- Modify environment variables

After changes:

```bash
# Clean previous build artifacts
snapcraft clean

# Rebuild
snapcraft

# Test locally
sudo snap install --dangerous --refresh privacy-filter_*.snap
```

### Adding New Engine Variants

1. Create new engine directory:

```bash
mkdir -p engines/nvidia-gpu
```

2. Create `engine.yaml`:

```yaml
name: nvidia-gpu
description: NVIDIA GPU accelerated inference
vendor: Canonical
grade: stable
devices:
  anyof:
    - type: gpu
      vendor: nvidia
      memory: 4G
components:
  - onnx-runtime-gpu
  - privacy-filter-model
```

3. Create `server` script:

```bash
#!/bin/bash -eux
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-0}
exec "$SNAP_COMPONENTS/onnx-runtime-gpu/server"
```

4. Update `snap/snapcraft.yaml` to include GPU runtime component

### Adding Model Variants

1. Download alternative model from HuggingFace:

```bash
huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model-quantized/model/
```

2. Create component in `snap/snapcraft.yaml`:

```yaml
components:
  privacy-filter-model-quantized:
    type: standard
    summary: Quantized Privacy Filter Model
    description: Quantized model for reduced memory usage
```

3. Add corresponding engine configuration

## Testing

### Unit Testing

```bash
# Run tests (if available)
python -m pytest tests/

# Run with coverage
python -m pytest --cov=. tests/
```

### Integration Testing

```bash
# Test locally without snap
python -c "from transformers import pipeline; \
  classifier = pipeline('token-classification', 'openai/privacy-filter'); \
  print(classifier('My email is test@example.com'))"

# Test snap installation
sudo snap install --dangerous privacy-filter_*.snap
sudo snap install --dangerous privacy-filter+*.comp

# Test server
sudo snap start privacy-filter
sleep 5
curl http://localhost:9090/v1/models
```

### Performance Testing

```bash
# Benchmark inference
python scripts/benchmark.py

# Profile memory usage
python -m memory_profiler scripts/inference.py

# Profile CPU usage
python -m cProfile scripts/inference.py
```

## Code Style & Linting

```bash
# Format Python code
black components/ scripts/

# Lint Python files
pylint components/ scripts/

# Type checking
mypy components/ scripts/

# Format shell scripts
shellcheck snap/hooks/* scripts/*.sh engines/*/server
```

## Documentation

- Update `README.md` for user-facing documentation
- Update `BUILD.md` for build instructions
- Update `DEVELOP.md` (this file) for developer information
- Add inline comments for complex logic

## Git Workflow

```bash
# Create feature branch
git checkout -b feature/new-engine-variant

# Make changes and commit
git add .
git commit -m "Add GPU engine support"

# Push to remote
git push origin feature/new-engine-variant

# Create Pull Request on GitHub
```

## Debugging

### Enable Debug Logging

```bash
# In snap/hooks/install
modelctl set debug=true

# View debug logs
snap logs privacy-filter -f
```

### Manual Server Testing

```bash
# Without snap, run directly
cd components/onnx-runtime
python -m transformers.onnx \
  --model="openai/privacy-filter" \
  --framework="pt" \
  --feature="token-classification" \
  --port="9090"

# In another terminal, test
curl http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My phone is 555-1234",
    "aggregation_strategy": "simple"
  }'
```

### Docker Development (Optional)

Create a `Dockerfile` for consistent development:

```dockerfile
FROM ubuntu:24.04

RUN apt update && apt install -y \
  python3 python3-pip git snapcraft \
  build-essential jq

WORKDIR /workspace
COPY . .

RUN pip install -r requirements-dev.txt

CMD ["/bin/bash"]
```

```bash
# Build and run
docker build -t privacy-filter-dev .
docker run -it -v $PWD:/workspace privacy-filter-dev
```

## Common Development Tasks

### Quick Build & Test

```bash
snapcraft && \
  sudo snap install --dangerous --refresh privacy-filter_*.snap && \
  sudo snap install --dangerous --refresh privacy-filter+*.comp && \
  sudo snap restart privacy-filter && \
  sleep 3 && \
  curl http://localhost:9090/v1/models
```

### Clean Everything

```bash
# Remove snap
sudo snap remove privacy-filter --purge

# Clean build
snapcraft clean --destructive

# Remove components
sudo snap remove privacy-filter+onnx-runtime --purge
sudo snap remove privacy-filter+privacy-filter-model --purge
```

### View Component Internals

```bash
# Mount and inspect component
mount=$(unsquashfs -l privacy-filter+privacy-filter-model.comp | head -5)
sudo unsquashfs -d /tmp/pf-model privacy-filter+privacy-filter-model.comp
tree /tmp/pf-model/
```

## Contributing Guidelines

1. **Code Quality**: Follow PEP 8 for Python, ShellCheck for bash
2. **Documentation**: Update relevant docs with changes
3. **Testing**: Add tests for new features
4. **Commits**: Use descriptive commit messages
5. **PRs**: Include description and testing instructions

## Resources

- [Snapcraft Documentation](https://snapcraft.io/docs)
- [Privacy Filter GitHub](https://github.com/openai/privacy-filter)
- [Transformers Documentation](https://huggingface.co/docs/transformers/)
- [ONNX Runtime Guide](https://onnxruntime.ai/docs/)
- [Ubuntu Inference Snaps](https://documentation.ubuntu.com/inference-snaps/)

## Support

- 📖 Read the [README.md](README.md)
- 🛠️ Check the [BUILD.md](BUILD.md)
- 💬 Open an issue for questions
- 🐛 Report bugs with detailed logs

---

Happy developing! 🚀
