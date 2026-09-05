#!/usr/bin/env bash
# ============================================================================
# Creates (or updates) the Lambda function FROM THE CONTAINER IMAGE built in
# infra/06_build_and_push_lambda_image.sh, and wires it to the SQS queue so
# it fires automatically whenever a transaction message arrives.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

QUEUE_ARN=$(cat "$(dirname "$0")/.queue_arn" 2>/dev/null || true)
LAMBDA_ECR_URI=$(cat "$(dirname "$0")/.lambda_ecr_uri" 2>/dev/null || true)

if [ -z "$QUEUE_ARN" ]; then
  echo "ERROR: infra/.queue_arn not found. Run infra/04_create_sqs_queue.sh first."
  exit 1
fi
if [ -z "$LAMBDA_ECR_URI" ]; then
  echo "ERROR: infra/.lambda_ecr_uri not found. Run infra/06_build_and_push_lambda_image.sh first."
  exit 1
fi

ROLE_ARN="arn:aws:iam::${AWS_ACCOUNT_ID}:role/${LAMBDA_ROLE_NAME}"

if aws lambda get-function --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  echo "Function exists - updating to the latest image..."
  aws lambda update-function-code \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --image-uri "${LAMBDA_ECR_URI}:latest" \
    --region "$AWS_REGION" >/dev/null
  aws lambda wait function-updated --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION"
else
  echo "Creating new Lambda function from container image..."
  aws lambda create-function \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --package-type Image \
    --code "ImageUri=${LAMBDA_ECR_URI}:latest" \
    --role "$ROLE_ARN" \
    --timeout 60 \
    --memory-size 512 \
    --region "$AWS_REGION" >/dev/null
  echo "Waiting for the function to become active..."
  aws lambda wait function-active --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION"
fi

echo "Setting environment variables..."
aws lambda update-function-configuration \
  --function-name "$LAMBDA_FUNCTION_NAME" \
  --environment "Variables={MODEL_BUCKET=$S3_BUCKET,MODEL_KEY_PREFIX=models/anomaly-detection/latest/,DYNAMODB_TABLE=$DYNAMODB_TABLE}" \
  --region "$AWS_REGION" >/dev/null
aws lambda wait function-updated --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION"

echo "Wiring the SQS queue as a trigger..."
EXISTING_MAPPING=$(aws lambda list-event-source-mappings \
  --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION" \
  --query "EventSourceMappings[?EventSourceArn=='$QUEUE_ARN'].UUID" --output text)

if [ -z "$EXISTING_MAPPING" ]; then
  aws lambda create-event-source-mapping \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --event-source-arn "$QUEUE_ARN" \
    --batch-size 10 \
    --region "$AWS_REGION" >/dev/null
  echo "SQS trigger created."
else
  echo "SQS trigger already exists - skipping."
fi

echo ""
echo "Lambda function ready: $LAMBDA_FUNCTION_NAME"
echo "It will now fire automatically whenever a message lands on the SQS queue."
