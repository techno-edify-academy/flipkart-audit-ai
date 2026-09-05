#!/usr/bin/env bash
# ============================================================================
# Creates the DynamoDB table that stores per-transaction risk scores.
# DynamoDB is "pay per request" here (no idle server cost) which is the
# cheapest option for a low-volume demo.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

if aws dynamodb describe-table --table-name "$DYNAMODB_TABLE" >/dev/null 2>&1; then
  echo "Table $DYNAMODB_TABLE already exists - skipping."
else
  aws dynamodb create-table \
    --table-name "$DYNAMODB_TABLE" \
    --attribute-definitions AttributeName=transaction_id,AttributeType=S \
    --key-schema AttributeName=transaction_id,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST \
    --region "$AWS_REGION"

  echo "Waiting for table to become active..."
  aws dynamodb wait table-exists --table-name "$DYNAMODB_TABLE"
  echo "Created table: $DYNAMODB_TABLE"
fi
