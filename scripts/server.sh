#!/bin/bash -eu

engine="$(modelctl show-engine --format=json | jq -r .name)"

# Export snap configuration as environment variables
# Users set via: snap set privacy-filter detect-networks=true

# Network entity detection
export PRIVACY_FILTER_DETECT_NETWORKS="${SNAP_PARAM_DETECT_NETWORKS:-$(snapctl get detect-networks 2>/dev/null || echo false)}"
export PRIVACY_FILTER_IPV4_ENABLED="${SNAP_PARAM_IPV4_ENABLED:-$(snapctl get ipv4-enabled 2>/dev/null || echo false)}"
export PRIVACY_FILTER_IPV6_ENABLED="${SNAP_PARAM_IPV6_ENABLED:-$(snapctl get ipv6-enabled 2>/dev/null || echo false)}"
export PRIVACY_FILTER_CIDR_ENABLED="${SNAP_PARAM_CIDR_ENABLED:-$(snapctl get cidr-enabled 2>/dev/null || echo false)}"
export PRIVACY_FILTER_HOSTNAME_ENABLED="${SNAP_PARAM_HOSTNAME_ENABLED:-$(snapctl get hostname-enabled 2>/dev/null || echo false)}"
export PRIVACY_FILTER_MAC_ADDRESS_ENABLED="${SNAP_PARAM_MAC_ADDRESS_ENABLED:-$(snapctl get mac-address-enabled 2>/dev/null || echo false)}"

# Optional LLM configuration (pre-configuration in snap)
export PRIVACY_FILTER_LLM_ENDPOINT="${SNAP_PARAM_LLM_ENDPOINT:-$(snapctl get llm-endpoint 2>/dev/null || echo '')}"
export PRIVACY_FILTER_LLM_API_KEY="${SNAP_PARAM_LLM_API_KEY:-$(snapctl get llm-api-key 2>/dev/null || echo '')}"
export PRIVACY_FILTER_LLM_MODEL="${SNAP_PARAM_LLM_MODEL:-$(snapctl get llm-model 2>/dev/null || echo 'claude-3-sonnet-20240229')}"

modelctl run "$SNAP/engines/$engine/server" --wait-for-components
