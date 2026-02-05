#!/bin/bash
# Generate typed API clients for mobile platforms
#
# Prerequisites:
#   npm install -g @openapitools/openapi-generator-cli
#   # or
#   brew install openapi-generator
#
# Usage:
#   ./scripts/generate_clients.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
CLIENTS_DIR="$PROJECT_DIR/clients"
OPENAPI_SPEC="$CLIENTS_DIR/openapi.json"

# Export OpenAPI schema first
echo "Exporting OpenAPI schema..."
cd "$PROJECT_DIR"
python scripts/export_openapi.py --output "$OPENAPI_SPEC"

# Check if openapi-generator is available
if ! command -v openapi-generator &> /dev/null; then
    echo "openapi-generator not found. Install with:"
    echo "  npm install -g @openapitools/openapi-generator-cli"
    echo "  # or"
    echo "  brew install openapi-generator"
    exit 1
fi

# Generate TypeScript client (for React Native)
echo ""
echo "Generating TypeScript client..."
openapi-generator generate \
    -i "$OPENAPI_SPEC" \
    -g typescript-fetch \
    -o "$CLIENTS_DIR/typescript" \
    --additional-properties=npmName=bee-service-client,supportsES6=true,typescriptThreePlus=true

# Generate Swift client (for iOS)
echo ""
echo "Generating Swift client..."
openapi-generator generate \
    -i "$OPENAPI_SPEC" \
    -g swift5 \
    -o "$CLIENTS_DIR/swift" \
    --additional-properties=projectName=BeeServiceClient,responseAs=AsyncAwait

# Generate Kotlin client (for Android)
echo ""
echo "Generating Kotlin client..."
openapi-generator generate \
    -i "$OPENAPI_SPEC" \
    -g kotlin \
    -o "$CLIENTS_DIR/kotlin" \
    --additional-properties=library=jvm-ktor,serializationLibrary=kotlinx_serialization

# Generate Dart client (for Flutter)
echo ""
echo "Generating Dart client..."
openapi-generator generate \
    -i "$OPENAPI_SPEC" \
    -g dart \
    -o "$CLIENTS_DIR/dart" \
    --additional-properties=pubName=bee_service_client

echo ""
echo "✅ Client generation complete!"
echo ""
echo "Generated clients:"
echo "  - TypeScript (React Native): $CLIENTS_DIR/typescript"
echo "  - Swift (iOS):               $CLIENTS_DIR/swift"
echo "  - Kotlin (Android):          $CLIENTS_DIR/kotlin"
echo "  - Dart (Flutter):            $CLIENTS_DIR/dart"
