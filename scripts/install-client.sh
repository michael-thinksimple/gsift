#!/bin/bash
# gsift client installer
# Usage: curl -fsSL https://raw.githubusercontent.com/mjfork/gsift/master/scripts/install-client.sh | bash

set -e

INSTALL_DIR="${HOME}/.local/bin"
SCRIPT_NAME="gsift-client"

mkdir -p "$INSTALL_DIR"

cat > "${INSTALL_DIR}/${SCRIPT_NAME}" << 'SCRIPT'
#!/bin/bash
# gsift-client - lightweight client for gsift server
# Usage: gsift-client [OPTIONS] <query>

set -e

# Default server (override with GSIFT_SERVER env var or --server)
SERVER="${GSIFT_SERVER:-}"
LIMIT=25
OFFSET=0
FOLDER=""
INCLUDE_SUMMARY=""
TYPE=""
JSON_OUTPUT=""
QUERY=""

usage() {
    cat << EOF
Usage: gsift-client [OPTIONS] <query>

Search a remote gsift server.

Options:
  -s, --server URL    Server URL (or set GSIFT_SERVER env var)
  -n, --limit N       Max results (default: 25)
  -o, --offset N      Skip first N results
  -f, --folder PATH   Limit to folder path
  -t, --type TYPE     Filter by type (doc, sheet, pdf, etc.)
  --summary           Include summaries in output
  --json              Output as JSON
  -h, --help          Show this help

Examples:
  gsift-client -s http://100.x.x.x:8080 "budget report"
  GSIFT_SERVER=http://100.x.x.x:8080 gsift-client "Q4 revenue"
  gsift-client --folder "/Finance" --type pdf "contracts"

EOF
    exit 0
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -s|--server)
            SERVER="$2"
            shift 2
            ;;
        -n|--limit)
            LIMIT="$2"
            shift 2
            ;;
        -o|--offset)
            OFFSET="$2"
            shift 2
            ;;
        -f|--folder)
            FOLDER="$2"
            shift 2
            ;;
        -t|--type)
            TYPE="$2"
            shift 2
            ;;
        --summary)
            INCLUDE_SUMMARY="true"
            shift
            ;;
        --json)
            JSON_OUTPUT="true"
            shift
            ;;
        -h|--help)
            usage
            ;;
        -*)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
        *)
            QUERY="$1"
            shift
            ;;
    esac
done

if [[ -z "$SERVER" ]]; then
    echo "Error: No server specified. Use --server URL or set GSIFT_SERVER env var." >&2
    exit 1
fi

if [[ -z "$QUERY" ]]; then
    echo "Error: No search query provided." >&2
    echo "Usage: gsift-client --server URL \"your query\"" >&2
    exit 1
fi

# Build URL with query params
URL="${SERVER}/search"
PARAMS="q=$(printf %s "$QUERY" | jq -sRr @uri)&limit=${LIMIT}&offset=${OFFSET}"

if [[ -n "$FOLDER" ]]; then
    PARAMS="${PARAMS}&folder=$(printf %s "$FOLDER" | jq -sRr @uri)"
fi

if [[ -n "$TYPE" ]]; then
    PARAMS="${PARAMS}&type=${TYPE}"
fi

if [[ -n "$INCLUDE_SUMMARY" ]]; then
    PARAMS="${PARAMS}&include_summary=true"
fi

# Make request
RESPONSE=$(curl -sS "${URL}?${PARAMS}" 2>&1) || {
    echo "Error: Failed to connect to server at ${SERVER}" >&2
    exit 1
}

# Check for error response
if echo "$RESPONSE" | jq -e '.detail' > /dev/null 2>&1; then
    echo "Error: $(echo "$RESPONSE" | jq -r '.detail')" >&2
    exit 1
fi

# Output results
if [[ -n "$JSON_OUTPUT" ]]; then
    echo "$RESPONSE" | jq .
else
    COUNT=$(echo "$RESPONSE" | jq -r '.count // 0')

    if [[ "$COUNT" -eq 0 ]]; then
        echo "No results found."
        exit 0
    fi

    echo "Found ${COUNT} result(s):"
    echo

    echo "$RESPONSE" | jq -r '.results[] | "  \(.name)\n    Path: \(.path)\n    Score: \(.score)\n    Link: \(.web_view_link // "N/A")\n"'
fi
SCRIPT

chmod +x "${INSTALL_DIR}/${SCRIPT_NAME}"

# Also create 'gsearch' alias for convenience
cat > "${INSTALL_DIR}/gsearch" << 'SCRIPT'
#!/bin/bash
# gsearch - shorthand for gsift-client
exec gsift-client "$@"
SCRIPT

chmod +x "${INSTALL_DIR}/gsearch"

echo "Installed gsift-client to ${INSTALL_DIR}/${SCRIPT_NAME}"
echo "Also installed 'gsearch' as shorthand"
echo
echo "Make sure ${INSTALL_DIR} is in your PATH:"
echo "  export PATH=\"\${HOME}/.local/bin:\${PATH}\""
echo
echo "Usage:"
echo "  gsift-client --server http://YOUR_TAILSCALE_IP:8080 \"search query\""
echo
echo "Or set GSIFT_SERVER in your shell config:"
echo "  export GSIFT_SERVER=http://YOUR_TAILSCALE_IP:8080"
echo "  gsift-client \"search query\""
echo "  gsearch \"search query\""
