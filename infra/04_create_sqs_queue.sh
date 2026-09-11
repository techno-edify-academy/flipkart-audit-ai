#!/usr/bin/env bash
# ============================================================================
# Creates the SQS queue that Lambda listens to for incoming transactions,
# plus a Dead Letter Queue (DLQ) to catch transactions that fail scoring
# repeatedly (so they're never silently lost, just set aside for review).
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

DLQ_NAME="${SQS_QUEUE_NAME}-dlq"
TMP_DIR=$(mktemp -d)

# --- Dead-letter queue first (the main queue needs its ARN) ---
DLQ_URL=$(aws sqs get-queue-url --queue-name "$DLQ_NAME" --region "$AWS_REGION" --query QueueUrl --output text 2>/dev/null || true)
if [ -z "$DLQ_URL" ]; then
  DLQ_URL=$(aws sqs create-queue --queue-name "$DLQ_NAME" --region "$AWS_REGION" --query QueueUrl --output text)
  echo "Created dead-letter queue: $DLQ_NAME"
else
  echo "Dead-letter queue already exists: $DLQ_NAME"
fi
DLQ_ARN=$(aws sqs get-queue-attributes --queue-url "$DLQ_URL" --attribute-names QueueArn --region "$AWS_REGION" --query 'Attributes.QueueArn' --output text)

# --- Main queue, with its attributes written to a JSON file (much less
#     error-prone than trying to escape nested JSON directly on the command
#     line, which is a common source of cryptic CLI errors) ---
cat > "$TMP_DIR/attributes.json" <<EOF
{
  "VisibilityTimeout": "60",
  "RedrivePolicy": "{\"deadLetterTargetArn\":\"$DLQ_ARN\",\"maxReceiveCount\":\"3\"}"
}
EOF

QUEUE_URL=$(aws sqs get-queue-url --queue-name "$SQS_QUEUE_NAME" --region "$AWS_REGION" --query QueueUrl --output text 2>/dev/null || true)
ATTRS_URI=$(to_file_uri "$TMP_DIR/attributes.json")
if [ -z "$QUEUE_URL" ]; then
  QUEUE_URL=$(aws sqs create-queue --queue-name "$SQS_QUEUE_NAME" --region "$AWS_REGION" \
    --attributes "$ATTRS_URI" --query QueueUrl --output text)
  echo "Created main queue: $SQS_QUEUE_NAME"
else
  aws sqs set-queue-attributes --queue-url "$QUEUE_URL" --region "$AWS_REGION" --attributes "$ATTRS_URI"
  echo "Main queue already exists, attributes refreshed: $SQS_QUEUE_NAME"
fi

rm -rf "$TMP_DIR"

echo "Main queue:  $QUEUE_URL"
echo "Dead-letter: $DLQ_URL  (messages that fail 3x land here for investigation)"

# Save the queue ARN + URL for later steps (Lambda trigger, cleanup)
QUEUE_ARN=$(aws sqs get-queue-attributes --queue-url "$QUEUE_URL" --attribute-names QueueArn --region "$AWS_REGION" --query 'Attributes.QueueArn' --output text)
echo "$QUEUE_ARN" > "$(dirname "$0")/.queue_arn"
echo "$QUEUE_URL" > "$(dirname "$0")/.queue_url"
echo ""
echo "Queue ARN saved for later steps: $QUEUE_ARN"
