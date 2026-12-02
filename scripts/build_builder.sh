#!/bin/sh
# Build only the fixture app and its locked runtime dependencies for Builder.
set -eu

: "${DESTINATION_DIR:?Builder must set DESTINATION_DIR}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python -m venv "$work/tools"
"$work/tools/bin/python" -m pip install --disable-pip-version-check 'uv==0.9.0'
"$work/tools/bin/uv" export --locked --no-dev --no-emit-project --format requirements-txt \
    --output-file "$work/requirements.txt" >/dev/null
mkdir -p "$DESTINATION_DIR"
cp -R src "$DESTINATION_DIR/"
"$work/tools/bin/uv" pip install --python "$(command -v python)" \
    --target "$DESTINATION_DIR/vendor" --require-hashes -r "$work/requirements.txt"
