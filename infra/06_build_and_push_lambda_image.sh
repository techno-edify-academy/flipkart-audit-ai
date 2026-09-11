#!/usr/bin/env bash
# ============================================================================
# Builds the Lambda container image and pushes it to ECR.
# Run infra/05_create_ecr_repos.sh first.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

REPO_NAME="${PROJECT_NAME}-lambda"
ECR_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${REPO_NAME}"

cd "$(dirname "$0")/.."

echo "Building the Lambda image (this can take a few minutes the first time)..."
docker build -f Dockerfile.lambda -t "$REPO_NAME:latest" .

echo "Tagging and pushing to ECR..."
docker tag "$REPO_NAME:latest" "$ECR_URI:latest"
retry docker push "$ECR_URI:latest"

echo "$ECR_URI" > infra/.lambda_ecr_uri
echo ""
echo "Lambda image pushed: $ECR_URI:latest"
