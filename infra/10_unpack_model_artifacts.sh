#!/usr/bin/env bash
# ============================================================================
# SageMaker always packages training output as a single model.tar.gz file.
# The Lambda handler expects three separate files at a known S3 prefix
# instead. This script bridges the two: download the tarball, unpack it,
# re-upload the individual files where Lambda looks for them.
#
# Run this AFTER infra/07_train_on_sagemaker.py finishes.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

MODEL_PREFIX="models/anomaly-detection/latest"
TMP_DIR=$(mktemp -d)

echo "Finding the most recent training job's output..."
LATEST_TARBALL=$(aws s3 ls "s3://$S3_BUCKET/models/anomaly-detection/" --recursive \
  | grep "model.tar.gz" | sort | tail -n 1 | awk '{print $4}')

if [ -z "$LATEST_TARBALL" ]; then
  echo "ERROR: no model.tar.gz found under s3://$S3_BUCKET/models/anomaly-detection/"
  echo "Did infra/07_train_on_sagemaker.py finish successfully?"
  exit 1
fi

echo "Found: s3://$S3_BUCKET/$LATEST_TARBALL"
aws s3 cp "s3://$S3_BUCKET/$LATEST_TARBALL" "$TMP_DIR/model.tar.gz"

cd "$TMP_DIR"
tar -xzf model.tar.gz
ls -la

for f in xgb_model.pkl preprocessor.pkl threshold.json feature_config.json; do
  if [ ! -f "$f" ]; then
    echo "ERROR: expected file $f not found inside model.tar.gz"
    exit 1
  fi
  aws s3 cp "$f" "s3://$S3_BUCKET/$MODEL_PREFIX/$f"
done

rm -rf "$TMP_DIR"
echo ""
echo "Model artifacts are now live at: s3://$S3_BUCKET/$MODEL_PREFIX/"
echo "The Lambda function (Part 7.11) reads from exactly this path."
