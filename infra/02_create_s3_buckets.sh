#!/usr/bin/env bash
# ============================================================================
# Creates the S3 bucket used for: training data, trained model artifacts,
# and (optionally) MLflow artifact storage.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

if aws s3api head-bucket --bucket "$S3_BUCKET" 2>/dev/null; then
  echo "Bucket $S3_BUCKET already exists - skipping."
else
  if [ "$AWS_REGION" == "us-east-1" ]; then
    aws s3api create-bucket --bucket "$S3_BUCKET" --region "$AWS_REGION"
  else
    aws s3api create-bucket --bucket "$S3_BUCKET" --region "$AWS_REGION" \
      --create-bucket-configuration LocationConstraint="$AWS_REGION"
  fi
  echo "Created bucket: $S3_BUCKET"
fi

# Block all public access - this bucket holds transaction data, never make it public.
aws s3api put-public-access-block --bucket "$S3_BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# Turn on versioning so you can never permanently lose a model artifact by accident.
aws s3api put-bucket-versioning --bucket "$S3_BUCKET" \
  --versioning-configuration Status=Enabled

echo "Uploading training data..."
DATA_DIR="$(dirname "$0")/../data"
aws s3 cp "$DATA_DIR/transactions.csv" "s3://$S3_BUCKET/training-data/transactions.csv"
aws s3 cp "$DATA_DIR/audit_clauses.csv" "s3://$S3_BUCKET/training-data/audit_clauses.csv"
aws s3 cp "$DATA_DIR/policy_documents.json" "s3://$S3_BUCKET/training-data/policy_documents.json"

echo ""
echo "S3 bucket ready: s3://$S3_BUCKET"
echo "  training-data/   <- input data for SageMaker training jobs"
echo "  models/           <- trained model artifacts will land here (Part 7.10)"
