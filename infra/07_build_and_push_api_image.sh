#!/usr/bin/env bash
# ============================================================================
# Builds the FastAPI document-classifier/RAG-assistant image and pushes it
# to ECR. This is the image ECS Fargate will run (Part 7.12 of the guide).
# Run infra/05_create_ecr_repos.sh first.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

ECR_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPO_NAME}"

cd "$(dirname "$0")/.."

echo "Building the API service image (this can take a few minutes the first time)..."
docker build -f Dockerfile.prod -t "$ECR_REPO_NAME:latest" .

echo "Tagging and pushing to ECR..."
docker tag "$ECR_REPO_NAME:latest" "$ECR_URI:latest"
retry docker push "$ECR_URI:latest"

echo "$ECR_URI" > infra/.api_ecr_uri
echo ""
echo "API image pushed: $ECR_URI:latest"
