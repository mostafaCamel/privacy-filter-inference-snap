# Privacy Filter Inference Snap

An Ubuntu inference snap for the [OpenAI Privacy Filter](https://huggingface.co/openai/privacy-filter) - a bidirectional token-classification model for detecting and masking personally identifiable information (PII) in text.

## About Privacy Filter

Privacy Filter is a production-ready model for:
- **PII Detection & Masking**: Identify and redact sensitive information in text
- **High-throughput Processing**: Designed for data sanitization workflows
- **Context-aware**: 128,000-token context window
- **On-premises Deployment**: Run privately without cloud dependencies
- **Customizable**: Fine-tunable for specific data distributions

### Model Details
- **Size**: 1.5B total parameters, 50M active parameters
- **Architecture**: Bidirectional token classifier with constrained Viterbi decoding
- **Detection Categories**: Account numbers, addresses, emails, person names, phone numbers, URLs, dates, secrets
- **License**: Apache 2.0 (permissive for commercial use)
- **Extension Support**: Can be extended with network entity detection (IPs, CIDRs, hostnames) via fine-tuning or pattern matching

### Supported Entity Types (Default)
- ✅ Email addresses
- ✅ Person names
- ✅ Phone numbers
- ✅ Physical addresses
- ✅ URLs/websites
- ✅ Account/credit card numbers
- ✅ Dates
- ✅ API keys & secrets
- ❌ IP addresses (requires extension - see NETWORK_ENTITY_EXTENSION.md)
- ❌ CIDR blocks (requires extension - see NETWORK_ENTITY_EXTENSION.md)
- ❌ Hostnames (requires extension - see NETWORK_ENTITY_EXTENSION.md)

## Building the Snap

### Prerequisites
- Ubuntu 24.04 or later
- Snapcraft installed: `sudo apt install snapcraft`
- At least 20GB free disk space
- Build tools: `sudo apt install curl jq tree`

### Download the Model

Before building, download the Privacy Filter model weights:

```bash
# Install huggingface_hub if not already installed
pip install huggingface-hub

# Download the model files
huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model/model/
```

Alternatively, download from: https://huggingface.co/openai/privacy-filter/tree/main

### Build Steps

```bash
# 1. Navigate to the project directory
cd privacy-filter-inference-snap

# 2. Create the snap
snapcraft

# 3. Install the snap and components
sudo snap install --dangerous *.snap
sudo snap install --dangerous *.comp
```

## Installation & Setup

### Install the Snap

```bash
# Download from Snap Store (once published)
sudo snap install privacy-filter

# Or install locally (development)
sudo snap install --dangerous *.snap && sudo snap install --dangerous *.comp
```

### Grant Required Permissions

```bash
# Allow hardware detection
sudo snap connect privacy-filter:hardware-observe

# Allow GPU access (if applicable)
sudo snap connect privacy-filter:opengl
```

### Auto-select Engine

```bash
# Automatically detect hardware and select the best engine
sudo privacy-filter use-engine --auto
```

## Usage

### Start the Inference Server

```bash
# Start the server as a background service
sudo snap start privacy-filter

# Or run in foreground for debugging
sudo privacy-filter server
```

### Access the OpenAI-compatible API

The server runs on `http://localhost:9090` by default and provides an OpenAI-compatible API endpoint:

```bash
# Check server status
curl http://localhost:9090/v1/models

# Example: Detect PII in text
curl -X POST http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My name is John Doe and my email is john@example.com",
    "aggregation_strategy": "simple"
  }'
```

### View Logs

```bash
# View service logs
snap logs privacy-filter -f

# View system-level logs
snap logs privacy-filter
```

### Stop the Server

```bash
sudo snap stop privacy-filter
```

## Configuration

### Change HTTP Port

```bash
sudo privacy-filter set http.port=8080
```

### View Current Configuration

```bash
sudo privacy-filter show
```

### Model Selection & Components

The snap supports multiple model variants and runtimes as components. To install additional components:

```bash
# List available components
sudo snap info privacy-filter

# Install additional model component
sudo snap install --dangerous privacy-filter+<component-name>.comp
```

### Engine Selection

The snap defaults to **CPU engine** for maximum compatibility:

```bash
# View current engine
sudo privacy-filter show-engine

# Switch to GPU (if installed and available)
sudo privacy-filter use-engine nvidia-gpu

# Change back to CPU
sudo privacy-filter use-engine generic-cpu
```

For more details on engine selection, see [Build Guide](BUILD.md#step-5-select--configure-engine).

## Harness Integration

To integrate Privacy Filter with application harnesses (OpenCode, OMP, etc.) for PII detection pipelines:

👉 **[See HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md)**

This includes:
- Architecture for harness → Privacy Filter → LLM pipelines
- Python client examples
- OpenCode integration
- OMP integration
- Configuration via environment variables and snap options
- Security and compliance setup
- Performance optimization

## Project Structure

```
privacy-filter-inference-snap/
├── snap/
│   ├── snapcraft.yaml          # Main snap configuration
│   └── hooks/
│       └── install             # Installation hook for setup
├── components/
│   ├── privacy-filter-model/   # Model weights component
│   │   ├── component.yaml
│   │   └── model/              # Model files (download separately)
│   └── onnx-runtime/           # ONNX runtime component
│       ├── component.yaml
│       └── server              # Runtime server script
├── engines/
│   └── generic-cpu/            # CPU-based inference engine
│       ├── engine.yaml         # Engine manifest
│       └── server              # Engine entry point
├── scripts/
│   └── server.sh               # Main server orchestrator
└── README.md
```

## Development

### Modify Snapcraft Configuration

Edit `snap/snapcraft.yaml` to:
- Add new engine variants (GPU support, different runtimes)
- Include additional model variants
- Change base image or add system dependencies

### Add GPU Support

To add GPU support, create a new engine:

```bash
mkdir -p engines/nvidia-gpu
# Create engine.yaml and server script for GPU variant
```

### Rebuild After Changes

```bash
# Clean previous builds
snapcraft clean

# Rebuild
snapcraft

# Reinstall
sudo snap install --dangerous --refresh *.snap
sudo snap install --dangerous --refresh *.comp
```

## Troubleshooting

### Server won't start
- Check permissions: `sudo snap connect privacy-filter:hardware-observe`
- View logs: `snap logs privacy-filter -f`
- Ensure model files are in `components/privacy-filter-model/model/`

### Hardware not detected
- Run with devmode: `sudo snap install --dangerous --devmode *.snap`
- Check system: `lscpu` and `nvidia-smi` (for GPU)

### High memory usage
- Use smaller model variant (quantized version)
- Adjust batch size in configuration
- Monitor with `snap logs privacy-filter`

## References

- [OpenAI Privacy Filter on HuggingFace](https://huggingface.co/openai/privacy-filter)
- [OpenAI Privacy Filter GitHub](https://github.com/openai/privacy-filter)
- [Ubuntu Inference Snaps Documentation](https://documentation.ubuntu.com/inference-snaps/)
- [Snapcraft Documentation](https://snapcraft.io/docs)
- [Privacy Filter Model Card](https://cdn.openai.com/pdf/c66281ed-b638-456a-8ce1-97e9f5264a90/OpenAI-Privacy-Filter-Model-Card.pdf)

## License

- **Privacy Filter Model**: Apache 2.0 (by OpenAI)
- **This Snap Package**: Apache 2.0 (by Canonical)

## Contributing

To contribute improvements or new engine variants:

1. Fork this repository
2. Create a feature branch
3. Submit a pull request

For major changes, please open an issue first to discuss.

## Support

- 📖 [Documentation](https://documentation.ubuntu.com/inference-snaps/)
- 🐛 [Report Issues](https://github.com/mostafaCamel/privacy-filter-inference-snap/issues)
- 💬 [Discussions](https://github.com/mostafaCamel/privacy-filter-inference-snap/discussions)
