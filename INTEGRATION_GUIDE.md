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
| **OpenCode user (Option A)**: Pre-configured LLM in snap | 5 mins | ❌ None | Part 1-4 + Section 5.1 |
| **OpenCode user (Option B)**: Per-request credentials | 15 mins | ✅ 10 lines | Part 1-4 + Section 5.2 |
| **OpenCode user (Option C)**: Reverse proxy + snap config | 15 mins | ❌ None | Part 1-4 + Section 5.3 |
| **OpenCode user (Option E)**: Custom JavaScript | 30 mins | ✅ 10 lines JS | Part 1-4 + Section 5.5 |
| **Ops**: Need audit logs for compliance | +15 mins | ⚠️ Optional logging | Add Part 8 |

**TL;DR**: 
- **Option A** (pre-configured snap): Zero code, simplest setup ✅ **RECOMMENDED**
- **Option B** (per-request): Flexible, needs 10 lines of backend code
- **Option C** (reverse proxy): Zero code if you have nginx/haproxy already
- **Option E** (custom JS): Full control, works in all cases
- **OpenAPI schema available**: `GET http://localhost:9090/openapi.json`

---

## Part 1: LXD VM Setup (Ubuntu 26.04)

### 1.1 Create LXD VM (not container)

```bash
# On your host machine
lxc launch ubuntu:26.04 privacy-filter-vm --vm \
  --config limits.cpu=4 \
  --config limits.memory=8GiB \
  --config limits.disk=50GiB

# Wait for VM to be ready
lxc exec privacy-filter-vm -- cloud-init status --wait

# Enter the VM
lxc exec privacy-filter-vm -- bash
```

**Note on disk size:**
- The snap build (including model weights) requires ~40GB
- 50GB gives comfortable headroom for `/tmp`, build artifacts, and testing
- If you have constrained disk space on host, minimum 30GB (but 50GB recommended)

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

snap refresh

apt autoremove -y

# Verify snapd
snap version

reboot
```

---

## Part 2: Install Privacy Filter Snap

### 2.1 Transfer and install snap

From your **host machine**:

```bash
lxc file push privacy-filter_1.0_amd64.snap privacy-filter-vm/root/
lxc file push privacy-filter+onnx-runtime.comp privacy-filter-vm/root/
lxc file push privacy-filter+privacy-filter-model.comp privacy-filter-vm/root/
```

Inside the VM:

```bash
snap install --dangerous /root/privacy-filter_1.0_amd64.snap
snap install --dangerous /root/privacy-filter+onnx-runtime.comp
snap install --dangerous /root/privacy-filter+privacy-filter-model.comp

# Verify
snap list | grep privacy-filter
snap components privacy-filter
snap services privacy-filter
```

Build the snap and both components from the current source before transferring
them. Older component packages may contain only metadata and cannot run the
server. For local builds the components must be installed manually: engine
selection cannot download them from the Snap Store.

---

## Part 3: Configure Privacy Filter for Anonymization

### 3.1 Set Snap Options

Inside the VM:

```bash
# Select the CPU engine after both components are installed
privacy-filter use-engine generic-cpu
privacy-filter show-engine

# View all options
snap get privacy-filter
```

**New: LLM Configuration in Snap Options (Optional)**

As of recent updates, Privacy Filter **CAN now store LLM credentials in snap options** for pre-configuration:

```bash
# OPTIONAL: Pre-configure LLM credentials in snap
snap set privacy-filter llm-api-key="sk-ant-your-actual-key"
snap set privacy-filter llm-endpoint="https://openrouter.ai/api/v1/chat/completions"
snap set privacy-filter llm-model="deepseek/deepseek-v4.1-flash-1017"

# Then restart to apply
snap restart privacy-filter.server
```

**When to use snap-configured LLM:**
- ✅ Single LLM for entire deployment
- ✅ You want simplest OpenCode integration (Option A, Section 5.1)
- ✅ You want credentials in one secure place

**When to use per-request credentials:**
- ✅ Multiple LLMs needed
- ✅ Per-request credential switching (Section 5.2 or 5.5)
- ✅ You prefer not to store credentials in snap

See **Part 5** for integration options.

### 3.2 Start Privacy Filter daemon

```bash
# Start the server and enable auto-start
snap start --enable privacy-filter.server

# Check status
snap services privacy-filter

# View logs
snap logs privacy-filter.server -f
```

Expected output: Service is `active` on port `9090`.

### 3.3 (Optional) Enable Network Entity Detection (IPs, CIDRs, Hostnames, MAC)

By default, Privacy Filter masks PII entities (email, phone, credit card, SSN). To also detect and mask **network entities**, configure these snap options:

```bash
# Enable network entity detection (regex-based pattern matching)
sudo snap set privacy-filter detect-networks=true

# Enable specific entity types you want to mask:
sudo snap set privacy-filter ipv4-enabled=true
sudo snap set privacy-filter ipv6-enabled=true
sudo snap set privacy-filter cidr-enabled=true
sudo snap set privacy-filter hostname-enabled=true
sudo snap set privacy-filter mac-address-enabled=true

snap restart privacy-filter.server
snap start --enable privacy-filter.server
```

**What this enables:**
- IPv4 addresses: `192.168.1.50` → `[IP_0]`
- IPv6 addresses: `2001:db8::1` → `[IP_0]`
- CIDR blocks: `10.0.0.0/8` → `[CIDR_0]`
- Hostnames: `db.prod.internal` → `[HOSTNAME_0]`
- MAC addresses: `aa:bb:cc:dd:ee:ff` → `[MAC_0]`

**Verify configuration:**
```bash
# View all options
snap get privacy-filter
```

**Restart service to apply changes:**
```bash
snap restart privacy-filter.server
```

Network detection supplements the model even when the model misses an address.
IP candidates are validated with Python's `ipaddress` module. Hostname matching
covers dotted names (such as `db.prod.internal`) and hyphenated names (such as
`prod-db-01`); ordinary single-label words are not automatically treated as
hostnames. Pattern matching is context-independent and can mask non-hostname
strings that have the same form.

Overlapping detections are merged and their entire combined span is masked.
Mapping values come from the original text so de-anonymization restores it
exactly. These rules apply to `/v1/anonymize`, `/v1/token-classification`, and user
messages processed by `/v1/query`. Detection does not guarantee that all possible
sensitive data will be found.

See [NETWORK_ENTITY_EXTENSION.md](./NETWORK_ENTITY_EXTENSION.md) for details.

---

## Part 4: Network Entity Masking (IPs, CIDRs, Hostnames)

### 4.1 Understand what Privacy Filter masks

Privacy Filter detects and masks PII entities by default:

| Entity Type | Example | Masked As | Required? |
|------------|---------|-----------|-----------|
| Email | user@example.com | [EMAIL_0], [EMAIL_1], etc. | ✅ Always |
| Phone | +1-555-0123 | [PHONE_0], [PHONE_1], etc. | ✅ Always |
| Credit Card | 4111-1111-1111-1111 | [CC_0], [CC_1], etc. | ✅ Always |
| SSN | 123-45-6789 | [SSN_0], [SSN_1], etc. | ✅ Always |
| IP Address | 192.168.1.50 | [IP_0], [IP_1], etc. | ⚠️ Optional* |
| IPv6 | 2001:db8::1 | [IP_0], [IP_1], etc. | ⚠️ Optional* |
| CIDR | 10.0.0.0/8 | [CIDR_0], [CIDR_1], etc. | ⚠️ Optional* |
| Hostname | db-server.prod | [HOSTNAME_0], [HOSTNAME_1], etc. | ⚠️ Optional* |
| MAC Address | aa:bb:cc:dd:ee:ff | [MAC_0], [MAC_1], etc. | ⚠️ Optional* |

**Note:** *Network entities (IP, CIDR, Hostname, MAC) must be explicitly enabled in **Part 3.3** above.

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
    {"entity": "IP", "word": "192.168.1.50", "start": 19, "end": 31, "score": 1.0},
    {"entity": "HOSTNAME", "word": "db.prod.internal", "start": 33, "end": 49, "score": 1.0},
    {"entity": "IP", "word": "10.0.0.5", "start": 71, "end": 79, "score": 1.0},
    {"entity": "CIDR", "word": "10.0.0.0/8", "start": 91, "end": 101, "score": 1.0}
  ]
}
```

### 4.3 Test de-anonymization endpoint

Use the same input as section 4.2 and capture the actual response. The request ID
is generated for each request; do not use the example UUID literally.

```bash
# Step 1: Mask the full example and save its response
MASK_RESPONSE=$(curl -fsS -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Database server at 192.168.1.50 (db.prod.internal) is down. Also check 10.0.0.5 on network 10.0.0.0/8",
    "aggregation_strategy": "simple"
  }')

printf '%s\n' "$MASK_RESPONSE" | jq .

# Step 2: Restore the returned masked text using its matching request ID
printf '%s\n' "$MASK_RESPONSE" \
  | jq '{text: .masked_text, request_id: .request_id}' \
  | curl -fsS -X POST http://localhost:9090/v1/deanonymize \
      -H "Content-Type: application/json" \
      --data-binary @- \
  | jq .
```

**Expected Response** (with the actual request ID from Step 1):

```json
{
  "text": "Database server at 192.168.1.50 (db.prod.internal) is down. Also check 10.0.0.5 on network 10.0.0.0/8",
  "mapping": {
    "[IP_0]": "192.168.1.50",
    "[IP_1]": "10.0.0.5",
    "[CIDR_0]": "10.0.0.0/8",
    "[HOSTNAME_0]": "db.prod.internal"
  },
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

Mappings are stored in server memory. Run both steps against the same running
server without restarting it between requests.

---

## Part 5: Using Privacy Filter (For OpenCode Users)

✅ **NEW: LLM credentials CAN now be pre-configured in the snap!**

Privacy Filter's `/v1/query` endpoint now supports **TWO ways** to get LLM credentials:

**Option 1: Pre-configured via snap (NEW - Easiest)**
```bash
# Set LLM credentials once in snap
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"
snap set privacy-filter llm-api-key="sk-ant-your-actual-key"
snap set privacy-filter llm-model="claude-3-sonnet-20240229"

# Then OpenCode just calls Privacy Filter, no credentials in request needed
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{"text": "My database at 192.168.1.50 is down"}'
```

**Option 2: Per-request credentials (For flexibility)**
```bash
# No snap configuration, pass credentials in each request
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My database at 192.168.1.50 is down",
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-your-actual-key",
      "model": "claude-3-sonnet-20240229"
    }
  }'
```

---

### 5.1 Option A: Pre-Configured LLM (Zero OpenCode code changes) ✅ NOW WORKS

**This is the EASIEST option if you just want to anonymize data before sending to LLM:**

**Setup (once per VM):**

```bash
# Step 1: Configure LLM credentials in snap
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"
snap set privacy-filter llm-api-key="sk-ant-your-actual-key"
snap set privacy-filter llm-model="claude-3-sonnet-20240229"

# Step 2: Restart server to apply changes
snap restart privacy-filter.server

# Step 3: Verify configuration
curl http://localhost:9090/v1/config | jq '.llm_configuration'
```

**Important:** After running `snap set`, you **must restart** the server for changes to take effect:
```bash
snap restart privacy-filter.server
```

(The configure hook will remind you of this automatically)

**OpenCode setup:**

```bash
# Simply point OpenCode to Privacy Filter
export LLM_ENDPOINT="http://localhost:9090/v1/query"

cd opencode
npm start
```

**How it works:**
1. OpenCode sends normal request (no llm_config needed):
   ```json
   {"text": "My database at 192.168.1.50 is down"}
   ```
2. Privacy Filter uses pre-configured LLM credentials from snap options
3. Privacy Filter anonymizes text → calls LLM → de-anonymizes response
4. OpenCode gets back normal text with real data restored

**Pros:**
- ✅ **ZERO code changes in OpenCode**
- ✅ Credentials configured once in snap
- ✅ Simple setup (just point OpenCode to Privacy Filter)
- ✅ Works with any OpenCode version
- ✅ Credentials can be changed without restarting snap

**Cons:**
- ❌ Credentials stored in snap (less flexible for multi-LLM)
- ❌ Can't switch LLM without reconfiguring snap
- ❌ Credentials tied to VM (not portable)

**Reality Check:**
✅ This option NOW WORKS as of the latest snap implementation!

---

### 5.2 Option B: Per-Request Credentials (Override snap config)

**Use this if you need to switch LLMs dynamically without reconfiguring snap:**

```bash
# No snap configuration needed (or set defaults if desired)
# Each request provides its own credentials

curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "text": "My database at 192.168.1.50 is down",
    "llm_config": {
      "api_endpoint": "https://api.anthropic.com/v1/messages",
      "api_key": "sk-ant-your-actual-key",
      "model": "claude-3-sonnet-20240229"
    }
  }'
```

**How it works:**
1. OpenCode sends request with llm_config in body
2. Privacy Filter checks: request llm_config → use it; else use snap config
3. Privacy Filter anonymizes text → calls LLM → de-anonymizes response
4. Response returned with real data restored

**Pros:**
- ✅ Full flexibility - switch LLMs per request
- ✅ No pre-configuration needed
- ✅ Per-request credentials override snap defaults
- ✅ Works even if snap is not configured

**Cons:**
- ❌ Requires backend code to construct llm_config
- ❌ Credentials sent in every request (larger payloads)
- ❌ Less convenient than pre-configured option

**When to use:**
- You need to support multiple different LLMs
- Different user groups should use different LLMs
- Credentials change frequently
- You prefer not to store credentials in snap

**OpenCode Integration:**
Requires backend code (see **Option D** below for JavaScript reference implementation)

---

### 5.3 Option C: Reverse Proxy + Pre-configured LLM

**Use this if you have nginx/haproxy and want centralized routing with pre-configured credentials:**

```bash
# Example: nginx reverse proxy config
server {
    listen 9090;
    
    # Route OpenCode's LLM calls to Privacy Filter
    location /v1/query {
        proxy_pass http://privacy-filter-snap:9090/v1/query;
        proxy_set_header Content-Type application/json;
    }
}
```

**VM Setup:**

```bash
# Configure LLM in snap (used automatically by proxy)
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"
snap set privacy-filter llm-api-key="sk-ant-your-actual-key"

# Then point OpenCode to proxy
export LLM_ENDPOINT="http://localhost:9090/v1/query"
```

**How it works:**
1. OpenCode sends request to proxy at http://localhost:9090/v1/query
2. Proxy forwards to Privacy Filter at http://privacy-filter-snap:9090/v1/query
3. Privacy Filter uses pre-configured snap credentials
4. Privacy Filter anonymizes → calls LLM → de-anonymizes
5. Response returned through proxy

**Pros:**
- ✅ Centralized routing
- ✅ Can add logging/monitoring at proxy level
- ✅ Pre-configured credentials in snap
- ✅ Zero OpenCode code changes

**Cons:**
- ❌ Requires nginx/haproxy setup
- ❌ Additional infrastructure component
- ❌ Proxy overhead on every request

**When to use:**
- You have nginx/haproxy already running
- You want centralized logging of LLM requests
- You're comfortable managing infrastructure
- You want pre-configured credentials

---

### 5.4 Option D: OpenAPI Client Generation

Privacy Filter is built with **FastAPI**, which automatically exposes an OpenAPI schema.

#### 5.4.1 View API documentation interactively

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

#### 5.4.2 Download OpenAPI Schema for Tooling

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

**How it works:**
1. Generate client code from OpenAPI schema
2. Generated client builds requests with proper structure
3. If using per-request credentials: construct llm_config in your code
4. If using snap pre-config: request doesn't need llm_config
5. Generated client sends request to Privacy Filter
6. Privacy Filter anonymizes → calls LLM → de-anonymizes

**Pros:**
- ✅ Strongly typed, IDE autocomplete
- ✅ Generated from official schema
- ✅ Multi-language support (Python, TypeScript, Go, etc.)
- ✅ Less manual code

**Cons:**
- ❌ Requires OpenAPI generator setup and tools
- ❌ Code generation step needed after schema changes
- ❌ Generated code is usually verbose
- ❌ Still requires you to construct llm_config manually

**When to use:**
- You have automated tooling set up for code generation
- You want type safety across your stack
- You need to support multiple programming languages
- You prefer not to hand-code API client logic

---

## 🎯 Recommendation: Option A (Pre-Configured) for Simplicity, Option E (JavaScript) for Flexibility

**Option A (Pre-Configured LLM) is Best For:**

1. ✅ **Simplest setup** - Just set snap options once
2. ✅ **Zero OpenCode changes** - Works with any version
3. ✅ **Easy to change LLM** - Just update snap options
4. ✅ **Perfect for single-LLM deployments** - Most common case
5. ✅ **Credentials in one secure place** - Snap options

**Option E (Custom JavaScript) is Best For:**

1. ✅ **Multiple LLMs** - Different credentials per request
2. ✅ **Full control** - You decide how to handle credentials
3. ✅ **Error handling** - Can catch and log failures
4. ✅ **Future Proof** - If Privacy Filter API changes, easy to update

**Don't Use:**
- ❌ **Option B** - Only if you absolutely need per-request flexibility without backend code
- ❌ **Option C** - Complex to set up nginx/haproxy for simple use case
- ❌ **Option D** - Code generation adds complexity for questionable benefit

**Why Options A/B/C Have Limitations:**

- **Option A** - Requires both Privacy Filter pre-config AND OpenCode support
- **Option B** - Proxy doesn't solve the llm_config problem, still needs backup plan
- **Option C** - OpenAPI generation is nice but still needs to handle llm_config

**Simple Truth:**
> You need 10 lines of JavaScript to reliably pass LLM credentials to Privacy Filter.
> There's no way around it without very specific infrastructure assumptions.

---

### 5.5 Option E: Custom JavaScript Integration (For Multi-LLM Flexibility)

**Use this if you need to support multiple LLMs or per-request credential switching:**

#### 5.5.1 Set Environment Variables

Create `.env` file in your OpenCode root:

```bash
# File: opencode/.env
LLM_ENDPOINT=https://api.anthropic.com/v1/messages
LLM_API_KEY=sk-ant-your-actual-key-here
LLM_MODEL=claude-3-sonnet-20240229
```

#### 5.5.2 Add Backend Route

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

#### 5.5.3 Wire Route Into Main App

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

#### 5.5.4 Start OpenCode

```bash
cd opencode
npm install  # if needed
npm start

# Users now access OpenCode at http://localhost:3000
```

---

### 5.6 Integration Decision Matrix

| Situation | Best Option | Effort | Code | Requirements |
|-----------|---|---|---|---|
| **Single LLM, simplest setup** | **A: Pre-Configured Snap** | 5 min | ❌ None | snap options set, OpenCode points to Privacy Filter |
| **Dynamic LLM switching per request** | **B: Per-Request Credentials** | 15 min | ✅ 10 lines | Backend code to construct llm_config |
| **Have nginx/haproxy + pre-config** | **C: Reverse Proxy** | 15 min | ❌ None | nginx/haproxy available |
| **Want type-safe, auto-generated client** | **D: OpenAPI Gen** | 20 min | Generated | OpenAPI generator CLI |
| **Full backend control, flexible** | **E: Custom JavaScript** | 30 min | ✅ 10 lines JS | None - works in all cases |

✅ **Recommended Setup:**
- **For most users:** Option A (pre-configured snap) + simple endpoint pointer
- **If you need flexibility:** Option E (custom JavaScript) with environment variables

---

### 5.7 User Experience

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

### 5.8 Multi-Turn Conversations with Full History (Optional)

If you want OpenCode to remember conversation history with unified PII masking, add this endpoint to `opencode/src/routes/llm.js`:

```javascript
// File: opencode/src/routes/llm.js (add this endpoint)

// Multi-turn: preserve conversation history with unified masking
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

**Request:**
```json
{
  "messages": [
    {"role": "user", "content": "Setup database on 192.168.1.50"},
    {"role": "assistant", "content": "I can help setup"},
    {"role": "user", "content": "Also add replica at 10.0.0.5"}
  ]
}
```

**Response:**
```json
{
  "answer": "Configure 192.168.1.50 as primary and 10.0.0.5 as replica...",
  "piiDetected": true
}
```

**Key features:**
- ✅ Full conversation history sent to LLM
- ✅ Unified masking across all turns (same IP always gets same mask)
- ✅ LLM understands full context
- ✅ Response automatically de-masked with real data

---

### 5.9 Testing (For Developers Only)

If you want to manually test Privacy Filter in isolation:

```bash
# Option A: Using snap pre-configured credentials
curl -X POST http://localhost:9090/v1/query \
  -H "Content-Type: application/json" \
  -d '{"text": "My server 192.168.1.50 is down"}' | jq '.deanonymized_response'

# Option B: Providing credentials in request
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

**Expected output:**
```
To fix 192.168.1.50, check the logs...
```

**But users don't do this**—they use OpenCode's UI from Step 4 above.

---

### 5.10 API Response Details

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

## Part 9: Uninstall and Purge

### 9.1 Stop the service

Inside the VM:

```bash
sudo snap stop privacy-filter.server
```

### 9.2 Uninstall (keep a snapshot)

```bash
sudo snap remove privacy-filter
```

This removes the snap, its components (`privacy-filter-model`, `onnx-runtime`), and its data directories. By default, snapd saves an automatic **snapshot** of the snap's configuration and data (including snap options such as `llm-api-key`), so you can restore it later:

```bash
# List saved snapshots
sudo snap saved

# Restore a snapshot after reinstalling (replace <set-id> with the ID from `snap saved`)
sudo snap restore <set-id>
```

### 9.3 Purge (remove everything, no snapshot)

Use this to make sure no configuration or credentials are left behind:

```bash
sudo snap remove --purge privacy-filter
```

`--purge` skips the automatic snapshot, so the stored LLM API key and all other snap options are deleted.

If you already removed the snap without `--purge`, delete the leftover snapshot:

```bash
sudo snap saved --abs-time | grep privacy-filter
sudo snap forget <set-id>
```

### 9.4 Verify removal

```bash
snap list | grep privacy-filter          # no output expected
sudo snap saved | grep privacy-filter    # no output expected after purge/forget
ls /var/snap/privacy-filter 2>/dev/null  # no output expected
```

### 9.5 (Optional) Clean up the host

On the **host machine**, remove the copied snap file from the VM, or delete the whole VM:

```bash
# Remove only the transferred snap file
lxc exec privacy-filter-vm -- rm -f /root/privacy-filter_1.0_amd64.snap

# Remove the port forward added in Part 7.2 (if any)
lxc config device remove privacy-filter-vm filter-forward

# Or delete the entire VM (irreversible)
lxc stop privacy-filter-vm
lxc delete privacy-filter-vm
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

If logs show `ModuleNotFoundError: No module named 'requests'`, the installed
snap is missing the HTTP client used by `/v1/query`. Rebuild and reinstall the
main snap with the updated `onnx-dependencies` part; updating only the runtime
component does not install this dependency. Then restart the server. Installing
`requests` in the VM's host Python does not add it to the confined snap.

OpenRouter uses the generic OpenAI-compatible request path:

```bash
snap set privacy-filter llm-endpoint="https://openrouter.ai/api/v1/chat/completions"
snap set privacy-filter llm-model="<your available OpenRouter model ID>"
snap restart privacy-filter.server
```

Set `llm-api-key` to your OpenRouter key as well. A missing `requests` module
fails before any provider request, so it does not establish whether the key
or model ID is valid.

Check snap logs and LLM API key:

```bash
snap logs privacy-filter.server | grep -i "llm\|error\|exception"
```

### HTTP 500 with a NumPy serialization error

If logs report `'numpy.float32' object is not iterable` in FastAPI's
`jsonable_encoder`, inference has returned but response serialization failed.
The server must convert NumPy scalar scores and offsets to native Python values.
Rebuild and reinstall the updated `onnx-runtime` component, then restart
`privacy-filter.server`. A restart without the updated component will not fix
this error. This error does not explain slow first-request inference.

### UNKNOWN placeholders or partially masked addresses

Aggregated Transformers results use `entity_group` rather than `entity`.
The updated server reads both formats to produce correctly named placeholders.
With network detection disabled, a model span containing only `.` will still mask
only that character. Enable `detect-networks` and the desired entity switches
from Part 3.3, reinstall the updated runtime component, and restart the service.
The network detector then identifies the complete supported address or hostname
and merges it with any overlapping model span. Inspect the actual output before
using it in an anonymization pipeline.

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
