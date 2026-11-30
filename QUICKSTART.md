# Quick Start Guide

Get up and running with the Privacy Filter Inference Snap in minutes!

## 5-Minute Quick Start

### 1. Install Prerequisites
```bash
sudo apt update
sudo apt install snapcraft jq tree
pip install huggingface-hub
```

### 2. Download Model
```bash
cd privacy-filter-inference-snap
mkdir -p components/privacy-filter-model/model

huggingface-cli download openai/privacy-filter \
  --local-dir components/privacy-filter-model/model/
```

### 3. Build Snap
```bash
snapcraft
```
⏱️ Takes ~20-30 minutes depending on internet speed

### 4. Install
```bash
sudo snap install --dangerous privacy-filter_1.0_amd64.snap
sudo snap install --dangerous privacy-filter+*.comp
```

### 5. Connect & Configure
```bash
sudo snap connect privacy-filter:hardware-observe
sudo privacy-filter use-engine --auto
```

### 6. Start Server
```bash
sudo snap start privacy-filter
sleep 5
```

### 7. Test It
```bash
# Check if running
curl http://localhost:9090/v1/models

# Detect PII
curl -X POST http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{"text": "My email is john@example.com", "aggregation_strategy": "simple"}'
```

Done! 🎉

---

## What It Does

Privacy Filter detects and masks **8 types of PII**:
- Person names
- Email addresses
- Phone numbers
- Home addresses
- Account numbers
- URLs
- Dates
- Secrets (API keys, etc.)

## Basic Usage Examples

### Python Client
```python
import requests

response = requests.post(
    "http://localhost:9090/v1/token-classification",
    json={
        "text": "Call me at 555-1234 or email test@example.com",
        "aggregation_strategy": "simple"
    }
)

for entity in response.json():
    print(f"{entity['entity_group']}: {entity['word']}")
```

### cURL Examples
```bash
# Simple detection
curl -X POST http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{"text": "My SSN is 123-45-6789"}'

# Check server status
curl http://localhost:9090/health

# View service config
sudo privacy-filter show
```

## Common Tasks

### View Logs
```bash
sudo snap logs privacy-filter -f
```

### Stop Service
```bash
sudo snap stop privacy-filter
```

### Change Port
```bash
sudo privacy-filter set http.port=8080
sudo snap restart privacy-filter
```

### Uninstall
```bash
sudo snap remove privacy-filter --purge
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Server won't connect" | Check logs: `snap logs privacy-filter -f` |
| "Permission denied" | Grant hardware access: `sudo snap connect privacy-filter:hardware-observe` |
| "Model files missing" | Re-download: `huggingface-cli download openai/privacy-filter --local-dir components/privacy-filter-model/model/` |
| "High memory usage" | Reduce batch size or use quantized model variant |

## Next Steps

- 📖 Read [README.md](README.md) for detailed documentation
- 🛠️ See [BUILD.md](BUILD.md) for complete build instructions
- 💻 Check [DEVELOP.md](DEVELOP.md) for development guide
- 🐛 Report issues on GitHub

## Need Help?

```bash
# View snap info
snap info privacy-filter

# Check all connections
snap connections privacy-filter

# View detailed logs
snap logs privacy-filter -n 50

# Check system hardware
lscpu
nvidia-smi  # (if GPU available)
```

---

**Happy detecting!** 🔐✨
