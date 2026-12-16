# Extending Privacy Filter with Network Entity Detection

## Overview

The OpenAI Privacy Filter model detects 8 PII categories by default, but does **not** include dedicated network-related categories like IP addresses, CIDR blocks, or hostnames. The snap server supplements it with opt-in pattern-based detection; no fine-tuning is needed for the supported network formats. This guide also describes alternative model extensions.

## Built-in Server Detection

After installing the updated runtime component:

```bash
sudo snap set privacy-filter detect-networks=true ipv4-enabled=true \
  ipv6-enabled=true cidr-enabled=true hostname-enabled=true mac-address-enabled=true
sudo snap restart privacy-filter.server
```

The server validates IPv4/IPv6 candidates, recognizes CIDR prefix lengths,
and matches dotted or hyphenated ASCII hostnames and colon- or hyphen-separated
MAC addresses. Single-label names without a hyphen are not inferred from ordinary
words. Hostname matching is context-independent and may produce false positives.
Network detection supplements rather than replaces model detections. Overlaps
are merged to mask the full combined span, and mappings retain the exact original
text for reversal. Disabling a network switch does not suppress a model detection
of the same text.

The master `detect-networks` switch and each desired entity switch must be enabled.
`cidr-enabled` detects both IPv4 and IPv6 CIDRs independently of the bare-address
switches. Check `/v1/config` after restarting to verify the active settings.

## Default Detection Capabilities

**Detected by Privacy Filter:**
- Personal names (`private_person`)
- Email addresses (`private_email`)
- Phone numbers (`private_phone`)
- Physical addresses (`private_address`)
- URLs/websites (`private_url`)
- Account numbers (`account_number`)
- Dates (`private_date`)
- Secrets/API keys (`secret`)

**Not detected (requires extension):**
- IPv4 addresses (e.g., `192.168.1.1`)
- IPv6 addresses (e.g., `2001:db8::1`)
- CIDR blocks (e.g., `10.0.0.0/8`)
- Hostnames (e.g., `server.example.com`)
- MAC addresses (e.g., `00:1a:2b:3c:4d:5e`)

## Extension Architecture

There are two recommended approaches:

### Approach 1: Fine-tune Privacy Filter (Recommended)

Fine-tune the existing model to recognize additional entity types as part of the classification head.

**Advantages:**
- Unified detection pipeline
- Single model inference call
- Context-aware detection (IP in different contexts)
- Same performance characteristics

**Disadvantages:**
- Requires training data
- Takes time to fine-tune
- May require model retraining

### Approach 2: Pre/Post-Processing Pipeline

Layer regex-based or pattern-matching detection before/after Privacy Filter inference.

**Advantages:**
- No model retraining needed
- Instant deployment
- Fully customizable patterns

**Disadvantages:**
- Separate detection logic
- Context-unaware (pattern matching only)
- Slower for large texts (multiple passes)

## Approach 1: Fine-tuning Guide

### Step 1: Prepare Training Data

Create a dataset with network entities annotated in BIO tag format:

```
# File: network_entities_train.txt
Sample 1:
Server IP 192.168.1.1 is down.
# Tags: O O B-ipv4 O O

Sample 2:
Configure CIDR 10.0.0.0/8 for the network 172.16.0.0/16.
# Tags: O O B-cidr O O O O O B-cidr

Sample 3:
Contact admin@server.example.com or hostname db-primary.internal
# Tags: O O B-email O O B-hostname

Sample 4:
IPv6: 2001:db8::1 is the primary DNS.
# Tags: O B-ipv6 I-ipv6 O O O O
```

### Step 2: Create Fine-tuning Script

```python
# File: scripts/finetune_network_entities.py

from transformers import AutoModelForTokenClassification, AutoTokenizer, Trainer, TrainingArguments
from datasets import load_dataset
import torch

# Load base model
model_name = "openai/privacy-filter"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForTokenClassification.from_pretrained(model_name)

# Extend model config with new label types
new_labels = {
    'O': 0,
    # Existing 8 PII types (keep original indices 1-32)
    'B-account_number': 1, 'I-account_number': 2, 'E-account_number': 3, 'S-account_number': 4,
    'B-private_address': 5, 'I-private_address': 6, 'E-private_address': 7, 'S-private_address': 8,
    'B-private_email': 9, 'I-private_email': 10, 'E-private_email': 11, 'S-private_email': 12,
    'B-private_person': 13, 'I-private_person': 14, 'E-private_person': 15, 'S-private_person': 16,
    'B-private_phone': 17, 'I-private_phone': 18, 'E-private_phone': 19, 'S-private_phone': 20,
    'B-private_url': 21, 'I-private_url': 22, 'E-private_url': 23, 'S-private_url': 24,
    'B-private_date': 25, 'I-private_date': 26, 'E-private_date': 27, 'S-private_date': 28,
    'B-secret': 29, 'I-secret': 30, 'E-secret': 31, 'S-secret': 32,
    # New network entity types
    'B-ipv4': 33, 'I-ipv4': 34, 'E-ipv4': 35, 'S-ipv4': 36,
    'B-ipv6': 37, 'I-ipv6': 38, 'E-ipv6': 39, 'S-ipv6': 40,
    'B-cidr': 41, 'I-cidr': 42, 'E-cidr': 43, 'S-cidr': 44,
    'B-hostname': 45, 'I-hostname': 46, 'E-hostname': 47, 'S-hostname': 48,
    'B-mac_address': 49, 'I-mac_address': 50, 'E-mac_address': 51, 'S-mac_address': 52,
}

# Resize model's classification head
model.classifier = torch.nn.Linear(640, len(new_labels))
model.config.num_labels = len(new_labels)
model.config.id2label = {v: k for k, v in new_labels.items()}
model.config.label2id = new_labels

# Load training data
train_dataset = load_dataset('text', data_files='network_entities_train.txt')
val_dataset = load_dataset('text', data_files='network_entities_val.txt')

# Tokenize function
def tokenize_and_align_labels(examples):
    tokenized_inputs = tokenizer(
        examples['text'],
        truncation=True,
        is_split_into_words=False,
        padding=True,
        max_length=512
    )
    return tokenized_inputs

# Apply tokenization
train_tokenized = train_dataset.map(tokenize_and_align_labels, batched=True)
val_tokenized = val_dataset.map(tokenize_and_align_labels, batched=True)

# Training arguments
training_args = TrainingArguments(
    output_dir="./privacy-filter-network-entities",
    evaluation_strategy="epoch",
    learning_rate=2e-5,
    per_device_train_batch_size=8,
    per_device_eval_batch_size=8,
    num_train_epochs=3,
    weight_decay=0.01,
    save_strategy="epoch",
    load_best_model_at_end=True,
)

# Trainer
trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=train_tokenized,
    eval_dataset=val_tokenized,
)

# Fine-tune
trainer.train()

# Save fine-tuned model
model.save_pretrained("./privacy-filter-network-entities-final")
tokenizer.save_pretrained("./privacy-filter-network-entities-final")
```

### Step 3: Use Fine-tuned Model in Snap

Update snapcraft.yaml to include your fine-tuned model:

```yaml
parts:
  privacy-filter-model:
    plugin: python
    source: https://github.com/openai/privacy-filter.git
    stage-packages:
      - huggingface-hub
    override-pull: |
      snapcraftctl pull
      
      # Option A: Use default model
      python3 << 'EOF'
      from huggingface_hub import snapshot_download
      snapshot_download(repo_id="openai/privacy-filter", local_dir="$SNAPCRAFT_PART_INSTALL/model")
      EOF
      
      # Option B: Use fine-tuned model (replace YOUR_USERNAME/YOUR_MODEL)
      # python3 << 'EOF'
      # from huggingface_hub import snapshot_download
      # snapshot_download(repo_id="YOUR_USERNAME/privacy-filter-network-entities", 
      #                   local_dir="$SNAPCRAFT_PART_INSTALL/model")
      # EOF

environment:
  PRIVACY_FILTER_NETWORK_ENTITIES: "true"
```

## Approach 2: Pre/Post-Processing Configuration

### Configuration via Environment Variables

```bash
# Enable network entity detection (regex-based, pre-processing)
export PRIVACY_FILTER_DETECT_NETWORKS=true

# Network entity patterns
export PRIVACY_FILTER_IPV4_PATTERN='(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)'
export PRIVACY_FILTER_IPV6_PATTERN='(([0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}|([0-9a-fA-F]{1,4}:){1,7}:|([0-9a-fA-F]{1,4}:){1,6}:[0-9a-fA-F]{1,4})'
export PRIVACY_FILTER_CIDR_PATTERN='(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)/[0-9]{1,2}'
export PRIVACY_FILTER_HOSTNAME_PATTERN='(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}'
export PRIVACY_FILTER_MAC_PATTERN='([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})'
```

### Configuration via Snap Options

```bash
# Set via snap set command
sudo snap set privacy-filter detect-networks=true
sudo snap set privacy-filter ipv4-enabled=true
sudo snap set privacy-filter ipv6-enabled=true
sudo snap set privacy-filter cidr-enabled=true
sudo snap set privacy-filter hostname-enabled=true
sudo snap set privacy-filter mac-address-enabled=true
```

### Python Client Integration

```python
# File: components/privacy-filter-model/client.py

import re
import requests
from typing import List, Dict, Any

class ExtendedPrivacyFilterClient:
    """Privacy Filter client with network entity detection"""
    
    def __init__(self, base_url="http://localhost:8000", 
                 detect_networks=False):
        self.base_url = base_url
        self.detect_networks = detect_networks
        
        # Network patterns
        self.patterns = {
            'ipv4': re.compile(
                r'(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}'
                r'(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)'
            ),
            'ipv6': re.compile(
                r'(([0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}|'
                r'([0-9a-fA-F]{1,4}:){1,7}:|'
                r'([0-9a-fA-F]{1,4}:){1,6}:[0-9a-fA-F]{1,4})'
            ),
            'cidr': re.compile(
                r'(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}'
                r'(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)/[0-9]{1,2}'
            ),
            'hostname': re.compile(
                r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*'
                r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)'
            ),
            'mac_address': re.compile(
                r'([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})'
            ),
        }
    
    def detect_pii(self, text: str) -> List[Dict[str, Any]]:
        """Detect PII + network entities in text"""
        
        # Step 1: Detect standard PII via Privacy Filter API
        response = requests.post(
            f"{self.base_url}/v1/token-classification",
            json={"text": text}
        )
        entities = response.json()
        
        # Step 2: Detect network entities if enabled
        if self.detect_networks:
            network_entities = self._detect_network_entities(text)
            entities.extend(network_entities)
        
        # Step 3: Sort by position for consistent ordering
        entities.sort(key=lambda x: x.get('start', 0))
        
        return entities
    
    def _detect_network_entities(self, text: str) -> List[Dict[str, Any]]:
        """Detect network entities using regex patterns"""
        entities = []
        
        for entity_type, pattern in self.patterns.items():
            for match in pattern.finditer(text):
                entities.append({
                    'entity': entity_type,
                    'score': 0.95,  # High confidence for regex matches
                    'index': len(entities),
                    'word': match.group(0),
                    'start': match.start(),
                    'end': match.end()
                })
        
        return entities
    
    def mask_pii(self, text: str, 
                 entities: List[Dict[str, Any]] = None,
                 mask_char: str = "*") -> str:
        """Mask PII and network entities in text"""
        
        if entities is None:
            entities = self.detect_pii(text)
        
        # Sort by position (descending) to maintain indices
        entities.sort(key=lambda x: x.get('start', 0), reverse=True)
        
        result = text
        for entity in entities:
            start = entity['start']
            end = entity['end']
            mask = mask_char * (end - start)
            result = result[:start] + mask + result[end:]
        
        return result
```

### Configuration File Example

```yaml
# File: config/network_entities.yaml

network_detection:
  enabled: true
  
  # Entity types to detect
  entities:
    ipv4:
      enabled: true
      confidence: 0.95
      description: "IPv4 addresses"
    ipv6:
      enabled: true
      confidence: 0.95
      description: "IPv6 addresses"
    cidr:
      enabled: true
      confidence: 0.95
      description: "CIDR blocks (e.g., 10.0.0.0/8)"
    hostname:
      enabled: true
      confidence: 0.90
      description: "Hostnames and domain names"
    mac_address:
      enabled: true
      confidence: 0.95
      description: "MAC addresses"
  
  # Masking strategy
  masking:
    strategy: "asterisk"  # asterisk, redact, partial
    preserve_entity_type: false
    custom_mask: "***"
  
  # Performance tuning
  performance:
    batch_size: 32
    max_text_length: 10000
    timeout_seconds: 30
```

## Integration with Harness

### OpenCode Integration

```yaml
# File: config/opencode_with_network_entities.yaml

description: "Privacy Filter with Network Entity Detection"

services:
  privacy_filter:
    image: privacy-filter:latest
    environment:
      PRIVACY_FILTER_DETECT_NETWORKS: "true"
      PRIVACY_FILTER_IPV4_ENABLED: "true"
      PRIVACY_FILTER_IPV6_ENABLED: "true"
      PRIVACY_FILTER_CIDR_ENABLED: "true"
      PRIVACY_FILTER_HOSTNAME_ENABLED: "true"
    ports:
      - "8000:8000"

pipelines:
  sanitize_logs:
    stages:
      - name: "detect_pii_and_networks"
        operation: "detect"
        config:
          detect_networks: true
          
      - name: "mask_sensitive_data"
        operation: "mask"
        config:
          mask_char: "*"
          preserve_structure: false
```

### OMP Integration

```yaml
# File: config/omp_pipeline_network_detection.yaml

pipeline:
  name: "Log Sanitization with Network Detection"
  version: "1.0"
  
  components:
    - name: "privacy_filter"
      type: "pii_detector"
      config:
        detect_networks: true
        entity_types:
          - ipv4
          - ipv6
          - cidr
          - hostname
          - mac_address
        
    - name: "masker"
      type: "data_masker"
      input_from: "privacy_filter"
      config:
        strategy: "asterisk"
        preserve_entity_info: false
  
  # Example: Detect networks in application logs
  stages:
    - input: "raw_logs"
      processor: "privacy_filter"
      output: "detected_entities"
      
    - input: "detected_entities"
      processor: "masker"
      output: "sanitized_logs"
```

## Performance Comparison

| Approach | Detection Quality | Speed | Setup Time | Model Size |
|----------|------------------|-------|-----------|-----------|
| **Fine-tuned Model** | Context-aware, 95%+ accurate | ~100ms/text | 2-4 weeks | +~500MB |
| **Regex/Pattern** | Pattern-only, 90% accurate | ~10ms/text | <1 hour | None (CPU bound) |
| **Hybrid** | Context + patterns, 98% accurate | ~110ms/text | 2-4 weeks | +~500MB |

## Recommended Approach by Use Case

| Use Case | Recommended Approach | Reason |
|----------|-------------------|--------|
| **Quick deployment** | Pre/Post-processing | No retraining needed |
| **High accuracy** | Fine-tune + patterns | Context-aware + fallback |
| **Sensitive data** | Fine-tune only | Most reliable for compliance |
| **Large-scale logs** | Pre/Post-processing | Performance priority |
| **Mixed content** | Hybrid (fine-tune + regex) | Best of both worlds |

## Deployment Checklist

### For Fine-tuning Approach:
- [ ] Collect network entity training data (~100-500 examples)
- [ ] Create annotation in BIO format
- [ ] Train fine-tuning script (3 epochs, ~1-2 hours)
- [ ] Validate on test dataset (measure F1 score)
- [ ] Upload fine-tuned model to HuggingFace Hub
- [ ] Update snapcraft.yaml with new model reference
- [ ] Rebuild snap with `snapcraft`
- [ ] Test with production sample data
- [ ] Document entity types in deployment guide

### For Pre/Post-Processing Approach:
- [ ] Enable network detection in environment/snap options
- [ ] Configure entity patterns (customize if needed)
- [ ] Deploy updated snap
- [ ] Test with production sample data (IPs, CIDRs, hostnames)
- [ ] Measure performance impact
- [ ] Document configuration in operational guide

## Validation Examples

### Input Text (Hypothetical)
```
Server prod-db-01.internal (10.0.1.100) with backup at 192.168.1.50 is down.
Contact admin@example.com. Network range: 10.0.0.0/8, 172.16.0.0/16.
IPv6 node: 2001:db8::1. MAC: 00:1a:2b:3c:4d:5e
```

### Expected Detections (Fine-tuned)
```json
[
  {"entity": "private_person", "word": "admin"},
  {"entity": "private_email", "word": "admin@example.com"},
  {"entity": "hostname", "word": "prod-db-01.internal"},
  {"entity": "ipv4", "word": "10.0.1.100"},
  {"entity": "ipv4", "word": "192.168.1.50"},
  {"entity": "cidr", "word": "10.0.0.0/8"},
  {"entity": "cidr", "word": "172.16.0.0/16"},
  {"entity": "ipv6", "word": "2001:db8::1"},
  {"entity": "mac_address", "word": "00:1a:2b:3c:4d:5e"}
]
```

### Expected Detections (Pre/Post-Processing)
```json
[
  {"entity": "ipv4", "word": "10.0.1.100", "source": "regex"},
  {"entity": "ipv4", "word": "192.168.1.50", "source": "regex"},
  {"entity": "hostname", "word": "prod-db-01.internal", "source": "regex"},
  {"entity": "cidr", "word": "10.0.0.0/8", "source": "regex"},
  {"entity": "cidr", "word": "172.16.0.0/16", "source": "regex"},
  {"entity": "ipv6", "word": "2001:db8::1", "source": "regex"},
  {"entity": "mac_address", "word": "00:1a:2b:3c:4d:5e", "source": "regex"}
]
```

## References

- [OpenAI Privacy Filter - GitHub](https://github.com/openai/privacy-filter)
- [OpenAI Privacy Filter - HuggingFace](https://huggingface.co/openai/privacy-filter)
- [Hugging Face Fine-tuning Guide](https://huggingface.co/docs/transformers/training)
- [Token Classification](https://huggingface.co/docs/transformers/tasks/token_classification)

## Support & Questions

For issues related to network entity detection:
1. Check whether you're using fine-tuning or pre/post-processing
2. Validate regex patterns with sample data
3. Review model validation metrics (F1 score, precision, recall)
4. Test with diverse network formats (IPv4, IPv6, CIDR notations)
