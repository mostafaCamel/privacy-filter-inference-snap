#!/bin/bash -eux
#
# Privacy Filter Model Download Script
# 
# This script downloads the Privacy Filter model from HuggingFace Hub
# with built-in caching support. Subsequent runs will use cached files
# for dramatically faster builds.
#
# Usage:
#   bash download_model.sh                      # Uses default settings
#   HF_REVISION=7ffa9a0 bash download_model.sh  # Download specific revision
#   MODEL_CACHE=/mnt/ssd bash download_model.sh # Use custom cache location
#

# Configuration
HF_MODEL="${HF_MODEL:=openai/privacy-filter}"
HF_REVISION="${HF_REVISION:=main}"
LOCAL_DIR="${LOCAL_DIR:=components/privacy-filter-model/model}"
HF_HOME="${HF_HOME:=$HOME/.cache/huggingface}"
HF_HUB_DOWNLOAD_TIMEOUT="${HF_HUB_DOWNLOAD_TIMEOUT:=600}"

# Ensure ~/.local/bin is in PATH (where hf CLI is installed)
export PATH="$HOME/.local/bin:$PATH"

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   Privacy Filter Model Download & Cache Manager            ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check if hf is installed
if ! command -v hf &> /dev/null; then
    echo -e "${YELLOW}⚠️  HuggingFace CLI not found. Installing...${NC}"
    echo ""
    
    # Install using official installer script
    echo -e "${BLUE}📥 Installing HuggingFace CLI...${NC}"
    curl -LsSf https://hf.co/cli/install.sh | bash
    
    # Add to PATH for this session after installation
    export PATH="$HOME/.local/bin:$PATH"
    
    if ! command -v hf &> /dev/null; then
        echo -e "${RED}❌ Installation failed. Please ensure hf is installed.${NC}"
        echo ""
        echo "If the script doesn't add hf to PATH, try:"
        echo "  export PATH=\$HOME/.local/bin:\$PATH"
        echo "  bash download_model.sh"
        echo ""
        exit 1
    fi
    
    echo -e "${GREEN}✅ HuggingFace CLI installed successfully${NC}"
    echo ""
fi

# Display configuration
echo -e "${BLUE}📋 Configuration:${NC}"
echo "  Repository:    $HF_MODEL"
echo "  Revision:      $HF_REVISION"
echo "  Cache dir:     $HF_HOME"
echo "  Local dir:     $LOCAL_DIR"
echo "  Timeout:       ${HF_HUB_DOWNLOAD_TIMEOUT}s"
echo ""

# Create local directory
mkdir -p "$LOCAL_DIR"

# Check cache status before download
echo -e "${BLUE}📂 Checking HuggingFace Hub cache...${NC}"
if [ -d "$HF_HOME/hub/models--openai--privacy-filter" ]; then
    echo -e "${GREEN}✅ Cache found for Privacy Filter model${NC}"
    CACHE_EXISTS=true
else
    echo -e "${YELLOW}⚠️  No cache found (this is first run)${NC}"
    CACHE_EXISTS=false
fi
echo ""

# Export environment for download
export HF_HOME
export HF_HUB_DOWNLOAD_TIMEOUT

# Download model
echo -e "${BLUE}📥 Downloading Privacy Filter model...${NC}"
echo "   This may take 40-50 minutes on first run (using cache on subsequent runs)"
echo ""

START_TIME=$(date +%s)

hf download "$HF_MODEL" \
    --revision "$HF_REVISION" \
    --local-dir "$LOCAL_DIR"

END_TIME=$(date +%s)
DURATION=$((END_TIME - START_TIME))
DURATION_MIN=$((DURATION / 60))
DURATION_SEC=$((DURATION % 60))

echo ""
echo -e "${GREEN}✅ Download complete in ${DURATION_MIN}m ${DURATION_SEC}s${NC}"
echo ""

# Create version info file
echo -e "${BLUE}📝 Creating version information file...${NC}"

cat > "$LOCAL_DIR/VERSION_INFO.txt" << EOF
╔════════════════════════════════════════════════════════════╗
║  Privacy Filter Model - Version Information               ║
╚════════════════════════════════════════════════════════════╝

Downloaded: $(date -u +"%Y-%m-%d %H:%M:%S UTC")
Duration:   ${DURATION_MIN}m ${DURATION_SEC}s
Repository: https://huggingface.co/$HF_MODEL
Revision:   $HF_REVISION
Cache Dir:  $HF_HOME

═══════════════════════════════════════════════════════════════

🔄 To re-download with cache (much faster):

  export HF_HOME=$HF_HOME
  bash download_model.sh

🔄 To download specific revision:

  HF_REVISION=<commit-hash> bash download_model.sh

🗑️  To clear cache and re-download:

  rm -rf $HF_HOME/hub/models--openai--privacy-filter
  bash download_model.sh

═══════════════════════════════════════════════════════════════

📦 Downloaded Files:

EOF

ls -lh "$LOCAL_DIR" | grep -v "^total" | awk '{printf "  %-40s %8s\n", $9, $5}' >> "$LOCAL_DIR/VERSION_INFO.txt"

cat >> "$LOCAL_DIR/VERSION_INFO.txt" << EOF

═══════════════════════════════════════════════════════════════

🏗️  Build the snap:

  snapcraft --destructive-mode

  or with custom cache:

  HF_HOME=$HF_HOME snapcraft --destructive-mode

═══════════════════════════════════════════════════════════════

📊 Model Specifications:

  Architecture:    Bidirectional token classifier
  Parameters:      1.5B total, 50M active  
  Context Window:  128,000 tokens
  Output Classes:  33 (8 PII types + background)
  License:         Apache 2.0
  
  PII Types Detected:
    - Names (PERSON)
    - Emails (EMAIL)
    - Phone numbers (PHONE)
    - IP addresses (IP_ADDRESS)
    - Social security numbers (SSN)
    - Credit card numbers (CREDIT_CARD)
    - Locations (LOCATION)
    - And more...

═══════════════════════════════════════════════════════════════
EOF

cat "$LOCAL_DIR/VERSION_INFO.txt"
echo ""

# Display cache statistics
echo -e "${BLUE}💾 Cache Statistics:${NC}"
echo "Cache dir: $HF_HOME"
if command -v du &> /dev/null; then
    echo -n "Cache size: "
    du -sh "$HF_HOME/hub" 2>/dev/null || echo "(no cache yet)"
fi
echo ""

# Summary
echo -e "${GREEN}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║ ✅ Ready to build!                                        ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""
echo "Next steps:"
echo "  1. Build the snap:"
if [ "$CACHE_EXISTS" = true ]; then
    echo "     snapcraft --destructive-mode"
else
    echo "     HF_HOME=$HF_HOME snapcraft --destructive-mode"
fi
echo ""
echo "  2. Future builds will use cached model (40-50x faster!)"
echo ""
