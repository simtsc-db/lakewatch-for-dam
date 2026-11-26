#!/usr/bin/env bash
# Runs terraform in this directory from anywhere. Set TF_DATA_DIR to keep .terraform/ elsewhere.
set -euo pipefail
exec "${TERRAFORM:-terraform}" -chdir="$(dirname "$0")" "$@"
