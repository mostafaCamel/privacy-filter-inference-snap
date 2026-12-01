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
| **OpenCode user (Option A)**: Environment vars only | 5 mins | ❌ None | Part 1-4 + Section 5.1 |
| **OpenCode user (Option B)**: Reverse proxy | 10 mins | ❌ None | Part 1-4 + Section 5.2 |
| **OpenCode user (Option D)**: Custom integration | 30 mins | ✅ 10 lines JS | Part 1-4 + Section 5.5 |
| **Ops**: Need audit logs for compliance | +15 mins | ⚠️ Optional logging | Add Part 8 |

**TL;DR**: 
- **Option A** (env vars): Zero code if OpenCode supports custom endpoints
- **Option B** (proxy): Zero code if you have nginx/haproxy
- **Option D** (JS - Recommended): Full control with 10 lines of code
- **OpenAPI schema available**: `GET http://localhost:9090/openapi.json`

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
# Step 1: Save the request_id from the previous response
REQUEST_ID="550e8400-e29b-41d4-a716-446655440000"

# Or extract it from the mask response:
MASK_RESPONSE=$(curl -s -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Database on 192.168.1.50", "aggregation_strategy": "simple"}')

REQUEST_ID=$(echo "$MASK_RESPONSE" | jq -r '.request_id')
echo "Request ID: $REQUEST_ID"

# Step 2: De-mask the response using that request_id
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d "{
    \"text\": \"To fix the issue on [IP_0], SSH into [HOSTNAME_0] and check /var/log\",
    \"request_id\": \"$REQUEST_ID\"
  }" | jq .
```

**Expected Response:**

```json
{
  "text": "To fix the issue on 192.168.1.50, SSH into db.prod.internal and check /var/log",
  "mapping": {
    "[IP_0]": "192.168.1.50",
    "[HOSTNAME_0]": "db.prod.internal"
  },
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

## Part 5: Using Privacy Filter (For OpenCode Users)

⚠️ **CRITICAL ARCHITECTURAL POINT:**

Privacy Filter's `/v1/query` endpoint requires LLM credentials in the request body:

```json
{
  "text": "user question",
  "llm_config": {
    "api_endpoint": "https://api.anthropic.com/v1/messages",
    "api_key": "sk-ant-...",
    "model": "claude-3-sonnet-20240229"
  }
}
```

**The llm_config must come from SOMEWHERE:**
- ✅ **Option D (JS):** OpenCode backend constructs it explicitly
- ✅ **Option A/B:** Privacy Filter pre-configured (Part 3) OR OpenCode passes it through
- ⚠️ **Option C (OpenAPI Gen):** Auto-generated client must handle llm_config

**You CANNOT just point OpenCode to Privacy Filter without handling llm_config.**

---

### 5.1 Option A: Environment Variables Only (Zero Code)

⚠️ **IMPORTANT PREREQUISITE:** Privacy Filter MUST be pre-configured with LLM credentials (from Part 3)

**This option works only if:**
1. Privacy Filter snap is configured with LLM credentials (Part 3), AND
2. OpenCode supports custom LLM endpoints AND passes request body unchanged

**If you completed Part 3, Privacy Filter already has:**
```bash
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"
snap set privacy-filter llm-api-key="sk-ant-your-key"
```

**Setup:**

```bash
# In VM with Privacy Filter running (already configured from Part 3)
export LLM_ENDPOINT="http://localhost:9090/v1/query"

cd opencode
npm start
```

**How it works:**
1. OpenCode sends request to Privacy Filter's `/v1/query` endpoint
2. Privacy Filter uses its pre-configured LLM credentials from snap settings
3. Privacy Filter anonymizes → calls LLM → de-anonymizes
4. Response returned with real data restored

**Pros:**
- ✅ Zero code changes in OpenCode
- ✅ Simplest setup (if prerequisites met)

**Cons:**
- ❌ Requires Privacy Filter to be pre-configured (Part 3)
- ❌ Requires OpenCode to support custom endpoints
- ❌ Limited flexibility (can't switch LLM without reconfiguring snap)
- ❌ Limited error handling

**Reality Check:**
Only use this if **BOTH** conditions are true:
1. ✅ Privacy Filter is pre-configured with LLM credentials (Part 3)
2. ✅ OpenCode sends requests to custom LLM endpoints unchanged

If either is false, use **Option B, C, or D instead.**

---

### 5.2 Option B: Reverse Proxy (Zero Code)

**Use a reverse proxy to route OpenCode's LLM requests to Privacy Filter:**

```bash
# Example: nginx reverse proxy
server {
    listen 9090;
    
    # Route OpenCode's LLM calls to Privacy Filter
    location /v1/query {
        proxy_pass http://privacy-filter-snap:9090/v1/query;
        proxy_set_header Content-Type application/json;
    }
}
```

**Then set:**
```bash
export LLM_ENDPOINT="http://localhost:9090/v1/query"
```

**Pros:**
- ✅ Zero code
- ✅ Works with any OpenCode setup
- ✅ Can add logging at proxy level

**Cons:**
- ❌ Requires nginx/haproxy setup
- ❌ Less control over request flow

---

### 5.3 Option C: OpenAPI Client Generation (Auto-generated Code)

Privacy Filter is built with **FastAPI**, which automatically exposes an OpenAPI schema.

#### 5.3.1 View API documentation interactively

Inside the VM:

```bash
# Interactive API documentation (Swagger UI)
# Open in browser: http://localhost:9090/docs

# Or alternative documentation (ReDoc)
# Open in browser: http://localhost:9090/redoc

# Or view the raw OpenAPI schema
curl http://localhost:9090/openapi.json | jq .
```

**Available Endpoints:**
```
POST /v1/anonymize       - Mask PII in text
POST /v1/deanonymize    - Restore PII using request_id
POST /v1/query          - Full pipeline (mask → LLM → de-mask)
```

#### 5.3.2 Download OpenAPI Schema for Tooling

```bash
# Save schema for code generation
curl http://localhost:9090/openapi.json > privacy-filter-openapi.json

# Use with OpenAPI generators (Python, TypeScript, Go, Java, etc.)
openapi-generator-cli generate \
  -i privacy-filter-openapi.json \
  -g typescript-fetch \
  -o ./generated-client
```

**Use this schema to:**
- ✅ Understand request/response schemas
- ✅ Generate type-safe client code
- ✅ Integrate with low-code platforms (Postman, Insomnia)
- ✅ Auto-generate documentation

**Pros:**
- ✅ Strongly typed, IDE autocomplete
- ✅ Generated from official schema
- ✅ Less manual code
- ✅ Multi-language support

**Cons:**
- ❌ Requires OpenAPI generator setup
- ❌ Code generation step needed after schema changes

---

## 🎯 Recommendation: Use Option D (JavaScript) for Production

**Why Option D is Most Reliable:**

1. ✅ **Explicit Control** - You construct llm_config in backend code
2. ✅ **Works in ALL cases** - No dependency on OpenCode features or snap pre-config
3. ✅ **Error Handling** - Can catch and log failures
4. ✅ **Easy to Debug** - Backend code is visible and testable
5. ✅ **Future Proof** - If Privacy Filter API changes, easy to update

**Why Options A/B/C Have Limitations:**

- **Option A** - Requires both Privacy Filter pre-config AND OpenCode support
- **Option B** - Proxy doesn't solve the llm_config problem, still needs backup plan
- **Option C** - OpenAPI generation is nice but still needs to handle llm_config

**Simple Truth:**
> You need 10 lines of JavaScript to reliably pass LLM credentials to Privacy Filter.
> There's no way around it without very specific infrastructure assumptions.

---

### 5.4 Option D - Custom JavaScript Integration (RECOMMENDED)

#### 5.4.1 Set Environment Variables

Create `.env` file in your OpenCode root:

```bash
# File: opencode/.env
LLM_ENDPOINT=https://api.anthropic.com/v1/messages
LLM_API_KEY=sk-ant-your-actual-key-here
LLM_MODEL=claude-3-sonnet-20240229
```

#### 5.4.2 Add Backend Route

Create `opencode/src/routes/llm.js`:

```javascript
// File: opencode/src/routes/llm.js
const express = require('express');
const router = express.Router();

// Single-turn: answer user questions with PII masking
router.post('/ask', async (req, res) => {
  try {
    const response = await fetch('http://localhost:9090/v1/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: req.body.question,
        llm_config: {
          api_endpoint: process.env.LLM_ENDPOINT,
          api_key: process.env.LLM_API_KEY,
          model: process.env.LLM_MODEL
        }
      })
    });

    const result = await response.json();
    res.json({
      question: req.body.question,
      answer: result.deanonymized_response  // Real data restored
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

module.exports = router;
```

#### 5.4.3 Wire Route Into Main App

Update `opencode/src/index.js` (or `app.js`):

```javascript
// File: opencode/src/index.js
const express = require('express');
const llmRoutes = require('./routes/llm');

const app = express();
app.use(express.json());

// Mount the LLM routes at /api/llm
app.use('/api/llm', llmRoutes);

app.listen(3000, () => {
  console.log('OpenCode with Privacy Filter running on port 3000');
});
```

Now the endpoint will be accessible at: `POST http://localhost:3000/api/llm/ask`

#### 5.4.4 Start OpenCode

```bash
cd opencode
npm install  # if needed
npm start

# Users now access OpenCode at http://localhost:3000
```

---

### 5.5 Integration Decision Matrix

| Situation | Best Option | Effort | Code | Requirements |
|-----------|---|---|---|---|
| **Privacy Filter pre-configured + OpenCode supports custom endpoints** | **A: Env Vars** | 5 min | ❌ None | Part 3 done, OpenCode supports endpoints |
| **You have nginx/haproxy in front** | **B: Reverse Proxy** | 10 min | ❌ None | nginx/haproxy available |
| **Want type-safe, auto-generated client** | **C: OpenAPI Gen** | 20 min | Generated | OpenAPI generator CLI |
| **Most Reliable (Recommended)** | **D: JavaScript** | 30 min | ✅ 10 lines | None - works in all cases |

⚠️ **Reality Check:**
- **Option A** is risky - requires specific OpenCode support and proper pre-configuration
- **Option B** requires infrastructure setup (nginx/haproxy)
- **Option C** requires build tools (OpenAPI generator)
- **Option D** works reliably in ALL cases - recommended for production

---

### 5.6 User Experience

**Users simply use OpenCode like normal:**

```
[OpenCode Web UI]
[Text: "My server 192.168.1.50 is down"]
[Click: Send]
   ↓ (backend calls Privacy Filter behind the scenes)
[Response: "To fix 192.168.1.50, check the logs..."]
```

**Users never see:**
- ❌ curl commands
- ❌ Masked text `[IP_0]`
- ❌ API calls
- ❌ Request/response JSON

Just normal OpenCode UI interaction.

---

### 5.7 For Multi-turn Conversations (Optional)

If you want OpenCode to remember conversation history, add this endpoint to `opencode/src/routes/llm.js`:

```javascript
// File: opencode/src/routes/llm.js (add this endpoint)

// Multi-turn: preserve conversation history
router.post('/chat', async (req, res) => {
  try {
    const response = await fetch('http://localhost:9090/v1/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: req.body.messages,  // Full conversation
        llm_config: {
          api_endpoint: process.env.LLM_ENDPOINT,
          api_key: process.env.LLM_API_KEY,
          model: process.env.LLM_MODEL
        }
      })
    });

    const result = await response.json();
    res.json({
      answer: result.deanonymized_response,
      piiDetected: result.entities.length > 0
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});
```

**Endpoint:** `POST http://localhost:3000/api/llm/chat`
```json
{
  "messages": [
    {"role": "user", "content": "Setup database on 192.168.1.50"},
    {"role": "assistant", "content": "I can help setup on [IP_0]"},
    {"role": "user", "content": "Also add replica at 10.0.0.5"}
  ]
}
```

**What you get back:**
```json
{
  "answer": "Configure 192.168.1.50 as primary and 10.0.0.5 as replica...",
  "piiDetected": true
}
```

**Key features:**
- ✅ Full conversation history sent to LLM
- ✅ Unified masking across all turns
- ✅ LLM understands full context
- ✅ Response automatically de-masked

---

### 5.8 Testing (For Developers Only)

If you want to manually test Privacy Filter in isolation:

```bash
# Optional: developers can test the Privacy Filter API
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My server 192.168.1.50 is down",
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-your-key",
      "model": "claude-3-sonnet-20240229"
    }
  }' | jq '.deanonymized_response'
```

**Expected:**
```
To fix 192.168.1.50, check the logs...
```

**But users don't do this**—they use OpenCode's UI from Step 4 above.

---

### 5.9 API Response Details

Privacy Filter returns:

```json
{
  "original_text": "My server 192.168.1.50 (prod-db.company.net) is down.",
  "masked_text": "My server [IP_0] ([HOSTNAME_0]) is down.",
  "llm_response": "To fix [IP_0], check logs on [HOSTNAME_0].",
  "deanonymized_response": "To fix 192.168.1.50, check logs on prod-db.company.net.",
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "entities": [
    {"entity": "IP", "word": "192.168.1.50", "score": 0.95},
    {"entity": "HOSTNAME", "word": "prod-db.company.net", "score": 0.92}
  ]
}
```

**Your backend only needs `deanonymized_response`** (the other fields are for debugging/auditing).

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

From host machine, test access to Privacy Filter:

```bash
# Test if Privacy Filter is accessible
curl -X POST http://<vm-ip>:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text":"test 192.168.1.1","aggregation_strategy":"simple"}' | jq .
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

Create `opencode/src/middleware/privacy-filter-logger.js`:

```javascript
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
    const dateStr = new Date().toISOString().split('T')[0];
    const logFile = path.join(this.logDir, `privacy-filter-${dateStr}.log`);
    fs.appendFileSync(logFile, `[${timestamp}] ${message}\n`);
    console.log(`[${timestamp}] ${message}`);
  }

  async queryWithLLM(text, llmConfig) {
    const requestId = Date.now();
    
    this.log(`[${requestId}] Query started`);
    this.log(`[${requestId}] Input (${text.length} chars): "${text.substring(0, 60)}..."`);

    try {
      const response = await fetch(`${this.baseUrl}/v1/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text,
          llm_config: llmConfig
        })
      });

      const data = await response.json();
      const { masked_text, deanonymized_response, entities } = data;

      this.log(`[${requestId}] ✅ Masking succeeded: Found ${entities.length} entities`);
      entities.forEach(e => {
        this.log(`[${requestId}]   - ${e.entity}: "${e.word}"`);
      });
      
      this.log(`[${requestId}] ✅ LLM call succeeded`);
      this.log(`[${requestId}] ✅ De-masking succeeded`);

      return data;
    } catch (error) {
      this.log(`[${requestId}] ❌ Error: ${error.message}`);
      throw error;
    }
  }
}

module.exports = PrivacyFilterLogger;
```

No additional npm dependencies needed—uses Node.js built-in `fetch` and `fs`.

### 8.2 Use in OpenCode

Update `opencode/src/routes/llm.js` to use logging:

```javascript
// File: opencode/src/routes/llm.js
const express = require('express');
const PrivacyFilterLogger = require('../middleware/privacy-filter-logger');

const router = express.Router();
const privacyFilter = new PrivacyFilterLogger();

router.post('/ask', async (req, res) => {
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

module.exports = router;
```

**Logs** are automatically saved to `opencode/logs/privacy-filter-YYYY-MM-DD.log`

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

---

## Appendix: Context Preservation & Unified Masking

### How Multi-Turn Context Works

**Key Feature**: The `/v1/query` endpoint sends the **entire conversation history** to the LLM while maintaining **consistent masking** across all turns.

#### Problem (Before):
```
Turn 1: "Setup on 192.168.1.50"
        → Sent as [{"role": "user", "content": "Setup on [IP_0]"}]

Turn 2: "Also add 10.0.0.5"
        → Sent as [{"role": "user", "content": "Also add [IP_1]"}]
        
❌ LLM lost Turn 1 context!
```

#### Solution (After):
```
Turn 1: "Setup on 192.168.1.50"
        Mapping: [IP_0] → 192.168.1.50

Turn 2: "Also add 10.0.0.5"
        Mapping: [IP_1] → 10.0.0.5
        
        Sent as:
        [
          {"role": "user", "content": "Setup on [IP_0]"},
          {"role": "assistant", "content": "OK, [IP_0] setup..."},
          {"role": "user", "content": "Also add [IP_1]"}
        ]
        
✅ LLM has full context AND consistent masking!
```

### Unified Mapping Example

Same entity always gets the same mask throughout the conversation:

```
Conversation references to 192.168.1.50:
  Message 1: "Server at 192.168.1.50"           → [IP_0]
  Message 2: "Replicate from 192.168.1.50"       → [IP_0]
  Message 3: "Configure 192.168.1.50 as primary" → [IP_0]
  LLM says: "Setup [IP_0]"                        → De-masked to 192.168.1.50
  
Result: LLM sees consistent [IP_0] throughout, ensuring understanding
```

### Implementation

1. **Extract entities from all user messages** in the conversation
2. **Build unified mapping** (deduplicate by value)
   - If `192.168.1.50` appears 3 times, it gets `[IP_0]` all 3 times
3. **Apply mapping consistently** to all messages
4. **Send full history** to LLM with masks
5. **De-mask response** using the same mapping

### Why This Matters

Without unified masking, LLM might see:
```
"Configure [IP_0] as primary"
"Replicate from [IP_7]"  ← Different mask for same IP!
"Setup [IP_2]"            ← Another different mask!
```

LLM would think these are three different IPs, leading to incorrect advice.

With unified masking, LLM correctly understands it's the same server referenced multiple times.
