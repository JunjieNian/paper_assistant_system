#!/bin/bash

# Docker-based LaTeX compilation script
# Usage: ./docker_compile.sh <input.tex> <output.pdf>

INPUT_FILE="$1"
OUTPUT_FILE="$2"

if [ -z "$INPUT_FILE" ] || [ -z "$OUTPUT_FILE" ]; then
    echo "Usage: $0 <input.tex> <output.pdf>"
    exit 1
fi

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "Docker is not installed. Please install Docker first."
    exit 1
fi

# Pull LaTeX Docker image if not exists
echo "Checking LaTeX Docker image..."
docker pull blang/latex:ubuntu 2>/dev/null || true

# Get absolute paths
INPUT_DIR=$(dirname "$(readlink -f "$INPUT_FILE")")
INPUT_BASENAME=$(basename "$INPUT_FILE")
OUTPUT_BASENAME=$(basename "$OUTPUT_FILE" .pdf)

# Run compilation
echo "Compiling $INPUT_BASENAME..."
docker run --rm \
    -v "$INPUT_DIR:/data" \
    -w /data \
    blang/latex:ubuntu \
    sh -c "xelatex -interaction=nonstopmode '$INPUT_BASENAME' && xelatex -interaction=nonstopmode '$INPUT_BASENAME'"

# Check if PDF was generated
PDF_PATH="${INPUT_DIR}/${INPUT_BASENAME%.tex}.pdf"
if [ -f "$PDF_PATH" ]; then
    mv "$PDF_PATH" "$OUTPUT_FILE"
    echo "Success! PDF saved to $OUTPUT_FILE"
    exit 0
else
    echo "Compilation failed - PDF not generated"
    exit 1
fi