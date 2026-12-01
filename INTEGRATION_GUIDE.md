# Privacy Filter + OpenCode Integration Guide (LXD VM)

## Architecture: Anonymization Pipeline

```
User Input with PII
  ↓
[PRIVACY FILTER SNAP: MASK]
  ↓
Anonymized question to LLM
  ↓
LLM (Claude/GPT) - sees NO real IPs/emails/hostnames
  ↓
Anonymized response
  ↓
[PRIVACY FILTER SNAP: DE-MASK]
  ↓
Final response with real data restored
  ↓
User gets answer
```

**Key Point**: The LLM never sees real IPs, hostnames, emails, phone numbers, etc. Only anonymized placeholders.

---

## Quick Start Comparison

| Need | Effort | Code Required | Path |
|------|--------|----------------|------|
| **End user**: Just want Privacy Filter to work | 15 mins | ❌ None | Part 1-4 + Part 6.1 |
| **OpenCode user**: Native snap integration | 20 mins | ❌ None—just config | Part 1-4 + Part 5 (Native) |
| **Developer**: Custom OpenCode with logging | 1 hour | ✅ Optional JS | Part 1-7 (Custom) |
| **Ops**: Need audit logs for compliance | +15 mins | ✅ Optional JS | Add Part 7 |

**Bottom line**: 
- **End users & OpenCode**: Install snap, call REST API. No code required.
- **Developers**: Optional JS middleware for custom logging/error handling.

---

## Part 1: LXD VM Setup (Ubuntu 26.04)

### 1.1 Create LXD VM (not container)

```bash
# On your host machine
lxc launch ubuntu:26.04 privacy-filter-vm --vm --config limits.cpu=4 --config limits.memory=8GB

# Wait for VM to be ready
lxc exec privacy-filter-vm -- cloud-init status --wait

# Enter the VM
lxc exec privacy-filter-vm -- bash
```

### 1.2 Inside the VM: Update and install dependencies

```bash
# Update system
apt update && apt upgrade -y

# Install essentials
apt install -y \
  curl wget git \
  python3 python3-pip \
  libssl3 ca-certificates \
  net-tools vim htop

# Install snapd (for running snaps)
apt install -y snapd
systemctl start snapd
systemctl enable snapd

# Verify snapd
snap version
```

---

## Part 2: Install Privacy Filter Snap

### 2.1 Transfer and install snap

From your **host machine**:

```bash
lxc file push privacy-filter_1.0_amd64.snap privacy-filter-vm/root/
```

Inside the VM:

```bash
snap install --dangerous /root/privacy-filter_1.0_amd64.snap

# Verify
snap list | grep privacy-filter
snap services privacy-filter
```

> **Note**: The snap already includes the Privacy Filter model (~2.8GB) built in, so no separate download needed.

---

## Part 3: Configure Privacy Filter for Anonymization

### 3.1 Set Snap Options

Inside the VM:

```bash
# Set LLM endpoint (Claude)
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"

# Set LLM API key (store securely)
snap set privacy-filter llm-api-key="sk-ant-your-actual-key-here"

# Set to CPU mode (default)
snap set privacy-filter engine="cpu"

# View all options
snap get privacy-filter
```

### 3.2 Start Privacy Filter daemon

```bash
# Start the server
snap start privacy-filter.server

# Enable auto-start
snap enable privacy-filter.server

# Check status
snap services privacy-filter

# View logs
snap logs privacy-filter.server -f
```

Expected output: Service is `active` on port `9090`.

---

## Part 4: Network Entity Masking (IPs, CIDRs, Hostnames)

### 4.1 Understand what Privacy Filter masks

The Privacy Filter model detects and masks:

| Entity Type | Example | Masked As |
|------------|---------|-----------|
| IP Address | 192.168.1.50 | [IP_0], [IP_1], etc. |
| CIDR | 10.0.0.0/8 | [CIDR_0], [CIDR_1], etc. |
| Hostname | db-server.prod | [HOSTNAME_0], [HOSTNAME_1], etc. |
| Email | user@example.com | [EMAIL_0], [EMAIL_1], etc. |
| Phone | +1-555-0123 | [PHONE_0], [PHONE_1], etc. |
| Credit Card | 4111-1111-1111-1111 | [CC_0], [CC_1], etc. |
| SSN | 123-45-6789 | [SSN_0], [SSN_1], etc. |

### 4.2 Test masking endpoint

Inside the VM, test the masking API:

```bash
# Test masking (anonymize)
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Database server at 192.168.1.50 (db.prod.internal) is down. Also check 10.0.0.5 on network 10.0.0.0/8",
    "aggregation_strategy": "simple"
  }' | jq .
```

**Expected Response:**

```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "masked_text": "Database server at [IP_0] ([HOSTNAME_0]) is down. Also check [IP_1] on network [CIDR_0]",
  "mapping": {
    "[IP_0]": "192.168.1.50",
    "[IP_1]": "10.0.0.5",
    "[CIDR_0]": "10.0.0.0/8",
    "[HOSTNAME_0]": "db.prod.internal"
  },
  "entities": [
    {"entity": "IP", "word": "192.168.1.50", "start": 24, "end": 38, "score": 0.95},
    {"entity": "HOSTNAME", "word": "db.prod.internal", "start": 40, "end": 56, "score": 0.92},
    {"entity": "IP", "word": "10.0.0.5", "start": 73, "end": 81, "score": 0.95},
    {"entity": "CIDR", "word": "10.0.0.0/8", "start": 94, "end": 104, "score": 0.93}
  ]
}
```

### 4.3 Test de-anonymization endpoint

```bash
# De-mask the response
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "To fix the issue on [IP_0], SSH into [HOSTNAME_0] and check /var/log. The subnet [CIDR_0] needs to allow port 3306 to [IP_1]",
    "request_id": "550e8400-e29b-41d4-a716-446655440000"
  }' | jq .
```

**Expected Response:**

```json
{
  "text": "To fix the issue on 192.168.1.50, SSH into db.prod.internal and check /var/log. The subnet 10.0.0.0/8 needs to allow port 3306 to 10.0.0.5",
  "mapping": {
    "[IP_0]": "192.168.1.50",
    "[IP_1]": "10.0.0.5",
    "[CIDR_0]": "10.0.0.0/8",
    "[HOSTNAME_0]": "db.prod.internal"
  },
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

## Part 5: Using Privacy Filter (For End Users & OpenCode)

The Privacy Filter snap exposes simple HTTP endpoints. **No code required—just call them from any tool.**

### 5.1 Basic Usage: Mask → Send to LLM → De-mask

This works with **any harness** (OpenCode, CLI tools, Python scripts, etc.):

```bash
# Step 1: Mask the user question
USER_QUESTION="My server 192.168.1.50 (prod-db.company.net) is experiencing issues. Email alerts@company.net if critical."

MASK_RESPONSE=$(curl -s -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$USER_QUESTION\", \"aggregation_strategy\": \"simple\"}")

MASKED_TEXT=$(echo "$MASK_RESPONSE" | jq -r '.masked_text')
REQUEST_ID=$(echo "$MASK_RESPONSE" | jq -r '.request_id')

echo "Masked: $MASKED_TEXT"

# Step 2: Send anonymized question to LLM
# (Your existing LLM integration - Privacy Filter is transparent to it)
LLM_RESPONSE="Check logs on [IP_0] and notify [EMAIL_0]. The network [HOSTNAME_0] needs investigation."

# Step 3: De-mask LLM response
FINAL_RESPONSE=$(curl -s -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$LLM_RESPONSE\", \"request_id\": \"$REQUEST_ID\"}")

echo "Final Response: $(echo "$FINAL_RESPONSE" | jq -r '.text')"
```

### 5.2 Native OpenCode Integration (No Code Required!)

**OpenCode users: You don't need to write any JavaScript.** Use the Privacy Filter snap's native `/v1/query` endpoint that orchestrates everything—including **full conversation history**.

#### Single-turn query:

```bash
# Single turn: just send the current question
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My server 192.168.1.50 (prod-db.company.net) is experiencing issues.",
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-your-actual-key-here",
      "model": "claude-3-sonnet-20240229"
    }
  }' | jq .
```

#### Multi-turn conversation with full history:

```bash
# Multi-turn: send entire conversation history with context
# Privacy Filter masks ALL user messages, sends full history to LLM
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {
        "role": "user",
        "content": "Setup a database server on 192.168.1.50 in the prod-db.company.net domain"
      },
      {
        "role": "assistant",
        "content": "I can help you setup on [IP_0] in [HOSTNAME_0]. What database engine?"
      },
      {
        "role": "user",
        "content": "PostgreSQL. Also configure 10.0.0.5 and 10.0.0.6 as replicas on the 10.0.0.0/8 network"
      }
    ],
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-your-actual-key-here",
      "model": "claude-3-sonnet-20240229"
    }
  }' | jq .
```

**Key feature**: Unified masking across the entire conversation:
- `192.168.1.50` → always `[IP_0]`
- `10.0.0.5` → always `[IP_1]`
- `10.0.0.6` → always `[IP_2]`
- `10.0.0.0/8` → always `[CIDR_0]`

LLM sees the **full context** with **consistent anonymization** throughout the conversation.

**Expected Response (single-turn):**

```json
{
  "original_text": "My server 192.168.1.50 (prod-db.company.net) is experiencing issues.",
  "masked_text": "My server [IP_0] ([HOSTNAME_0]) is experiencing issues.",
  "llm_response": "To fix [IP_0], check the logs on [HOSTNAME_0]. Try restarting the service.",
  "deanonymized_response": "To fix 192.168.1.50, check the logs on prod-db.company.net. Try restarting the service.",
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "entities": [
    {"entity": "IP", "word": "192.168.1.50", "start": 10, "end": 24, "score": 0.95},
    {"entity": "HOSTNAME", "word": "prod-db.company.net", "start": 26, "end": 45, "score": 0.92}
  ]
}
```

**Expected Response (multi-turn):**

```json
{
  "original_messages": [
    {"role": "user", "content": "Setup database on 192.168.1.50 in prod-db.company.net"},
    {"role": "assistant", "content": "I'll help setup on [IP_0] in [HOSTNAME_0]"},
    {"role": "user", "content": "Also configure 10.0.0.5 and 10.0.0.6 replicas on 10.0.0.0/8"}
  ],
  "masked_messages": [
    {"role": "user", "content": "Setup database on [IP_0] in [HOSTNAME_0]"},
    {"role": "assistant", "content": "I'll help setup on [IP_0] in [HOSTNAME_0]"},
    {"role": "user", "content": "Also configure [IP_1] and [IP_2] replicas on [CIDR_0]"}
  ],
  "llm_response": "Configure [IP_0] as primary and [IP_1], [IP_2] as replicas on [CIDR_0] using streaming replication.",
  "deanonymized_response": "Configure 192.168.1.50 as primary and 10.0.0.5, 10.0.0.6 as replicas on 10.0.0.0/8 using streaming replication.",
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "entities": [...],
  "shared_mapping": {
    "[IP_0]": "192.168.1.50",
    "[IP_1]": "10.0.0.5",
    "[IP_2]": "10.0.0.6",
    "[CIDR_0]": "10.0.0.0/8",
    "[HOSTNAME_0]": "prod-db.company.net"
  }
}
```

**That's it.** One endpoint call. The Privacy Filter snap handles:
1. ✅ Masks all user messages in conversation history
2. ✅ Uses **unified mapping** across conversation (same IP always gets same mask)
3. ✅ Sends **full conversation history** to LLM
4. ✅ De-masks LLM response with original values
5. ✅ Returns everything

**Integration with OpenCode** (pseudocode):

```javascript
// OpenCode's existing LLM integration, simplified
async function askWithPrivacyFilter(userQuestion) {
  const response = await fetch('http://localhost:9090/v1/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      text: userQuestion,
      llm_config: {
        api_endpoint: process.env.LLM_ENDPOINT,
        api_key: process.env.LLM_API_KEY,
        model: 'claude-3-sonnet-20240229'
      }
    })
  });

  const result = await response.json();
  return result.deanonymized_response; // User gets answer with real IPs/hostnames
}
```

**Setup in OpenCode** (also no code—just environment variables):

```bash
# Inside the VM with Privacy Filter snap running
export PRIVACY_FILTER_URL="http://localhost:9090"
export LLM_ENDPOINT="https://api.anthropic.com/v1/messages"
export LLM_API_KEY="sk-ant-your-key-here"
export LLM_MODEL="claude-3-sonnet-20240229"

# Start OpenCode
npm start
```

Then OpenCode just references these env vars. Done.

---

## Part 6: Testing & Verification

### 6.1 Simple end-user test

Test with curl:

```bash
# Full pipeline with native /v1/query endpoint
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Issue on 192.168.1.50? Contact admin@example.com",
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-...",
      "model": "claude-3-sonnet-20240229"
    }
  }' | jq '{original: .original_text, masked: .masked_text, final: .deanonymized_response}'
```

Expected output:
```json
{
  "original": "Issue on 192.168.1.50? Contact admin@example.com",
  "masked": "Issue on [IP_0]? Contact [EMAIL_0]",
  "final": "Issue on 192.168.1.50? Contact admin@example.com"
}
```

### 6.2 Verify PII is NOT sent to LLM

**Key point**: The LLM never receives real data. Privacy Filter automatically masks everything before the question reaches the LLM, and de-masks everything before returning to the user.

Verification checks:
- Masked text should only contain `[IP_0]`, `[HOSTNAME_0]`, etc.
- Real IPs/hostnames should **never** appear in LLM requests
- De-masked response should restore all real values

---

## Part 7 (Optional): Network Configuration for VM

### 7.1 Access from host machine

Inside VM, find its IP:

```bash
ip addr show
# Look for inet address (usually 10.x.x.x for LXD VMs)
```

From host machine:

```bash
# Access Privacy Filter
curl http://<vm-ip>:9090/health
```

### 7.2 Set up port forwarding (optional)

From host machine:

```bash
# Forward host port 9090 to VM port 9090
lxc config device add privacy-filter-vm filter-forward proxy \
  listen=tcp:127.0.0.1:9090 \
  connect=tcp:127.0.0.1:9090
```

---

## Part 8 (Optional): Advanced OpenCode Integration with Logging

**Only needed if you want:** detailed logging, error handling, audit trails, or custom LLM provider support.

Otherwise, the native `/v1/query` endpoint is fully sufficient.

### 8.1 Create logging wrapper

Create `opencode/middleware/privacy-filter-logger.js`:

```javascript
const axios = require('axios');
const fs = require('fs');
const path = require('path');

class PrivacyFilterLogger {
  constructor(baseUrl = 'http://localhost:9090') {
    this.baseUrl = baseUrl;
    this.logDir = path.join(__dirname, '../logs');
    if (!fs.existsSync(this.logDir)) {
      fs.mkdirSync(this.logDir, { recursive: true });
    }
  }

  log(message) {
    const timestamp = new Date().toISOString();
    const logFile = path.join(this.logDir, `privacy-filter-${new Date().toISOString().split('T')[0]}.log`);
    fs.appendFileSync(logFile, `[${timestamp}] ${message}\n`);
    console.log(`[${timestamp}] ${message}`);
  }

  async queryWithLLM(text, llmConfig) {
    const requestId = Date.now();
    
    this.log(`[${requestId}] Query started`);
    this.log(`[${requestId}] Input (${text.length} chars): "${text.substring(0, 60)}..."`);

    try {
      const response = await axios.post(`${this.baseUrl}/v1/query`, {
        text,
        llm_config: llmConfig
      });

      const { masked_text, deanonymized_response, entities } = response.data;

      this.log(`[${requestId}] ✅ Masking succeeded: Found ${entities.length} entities`);
      entities.forEach(e => {
        this.log(`[${requestId}]   - ${e.entity}: "${e.word}"`);
      });
      
      this.log(`[${requestId}] ✅ LLM call succeeded`);
      this.log(`[${requestId}] ✅ De-masking succeeded`);

      return response.data;
    } catch (error) {
      this.log(`[${requestId}] ❌ Error: ${error.message}`);
      throw error;
    }
  }
}

module.exports = PrivacyFilterLogger;
```

### 8.2 Use in OpenCode

```javascript
const express = require('express');
const PrivacyFilterLogger = require('./middleware/privacy-filter-logger');

const app = express();
const privacyFilter = new PrivacyFilterLogger();

app.post('/api/llm/ask', async (req, res) => {
  try {
    const result = await privacyFilter.queryWithLLM(req.body.question, {
      api_endpoint: process.env.LLM_ENDPOINT,
      api_key: process.env.LLM_API_KEY,
      model: process.env.LLM_MODEL || 'claude-3-sonnet-20240229'
    });

    res.json({
      question: req.body.question,
      answer: result.deanonymized_response,
      pii_removed: result.entities.length > 0
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.listen(3000, () => console.log('OpenCode ready'));
```

---

## Troubleshooting

### Privacy Filter not responding

```bash
snap logs privacy-filter.server -f
# Check if model files exist
ls -lh /root/.cache/huggingface/hub/models--openai--privacy-filter/
```

### LLM endpoint error

Check snap logs and LLM API key:

```bash
snap logs privacy-filter.server | grep -i "llm\|error\|exception"
```

### Request fails midway

Add debugging:

```bash
# Test individual endpoints
curl -X POST http://localhost:9090/v1/anonymize -d '{"text":"test","aggregation_strategy":"simple"}' | jq .
curl -X GET http://localhost:9090/health | jq .
```

---

## Summary

You now have:

1. **LXD VM** with Ubuntu 26.04 running Privacy Filter snap
2. **Privacy Filter snap** with `/v1/query` endpoint—handles mask → LLM → de-mask automatically
3. **Simple integration**: Any harness (OpenCode, CLI, Python) just needs to call REST API
4. **Testing** to verify no PII reaches LLM
5. **Optional**: Advanced logging/auditing for custom needs

**For end users**: Install snap, call HTTP endpoint. No code.

**For OpenCode users**: Call `/v1/query` with LLM config. No middleware code needed.

**For developers**: Optional logging wrapper available if needed.

The LLM **never sees real infrastructure data**—perfect for DevOps asking sensitive questions.
