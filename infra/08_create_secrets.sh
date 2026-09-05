#!/usr/bin/env bash
# ============================================================================
# Stores your OpenAI API key in AWS Secrets Manager, so it never sits in
# plain text in your code, your Docker image, or your Lambda console.
#
# USAGE:
#   ./07_create_secrets.sh sk-your-real-openai-key-here
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

if [ -z "$1" ]; then
  echo "Usage: $0 <your-openai-api-key>"
  echo "  (get one from https://platform.openai.com/api-keys - see Part 6.1 of the guide)"
  exit 1
fi

OPENAI_KEY="$1"

if aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  aws secretsmanager put-secret-value --secret-id "$SECRET_NAME" \
    --secret-string "{\"OPENAI_API_KEY\":\"$OPENAI_KEY\"}" --region "$AWS_REGION"
  echo "Updated existing secret: $SECRET_NAME"
else
  aws secretsmanager create-secret --name "$SECRET_NAME" \
    --description "OpenAI API key for $PROJECT_NAME" \
    --secret-string "{\"OPENAI_API_KEY\":\"$OPENAI_KEY\"}" --region "$AWS_REGION"
  echo "Created secret: $SECRET_NAME"
fi

echo ""
echo "Your OpenAI key is now stored securely in AWS Secrets Manager."
echo "Lambda and ECS will be configured to read it from there at runtime (Parts 11 and 13)."
