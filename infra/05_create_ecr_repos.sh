#!/usr/bin/env bash
# ============================================================================
# Creates TWO ECR (Elastic Container Registry) repositories - AWS's private
# Docker Hub:
#   1. <project>-api    - the FastAPI document-classifier/RAG service (ECS)
#   2. <project>-lambda - the anomaly-scoring function, packaged as a
#                          container image instead of a .zip
#
# Why a container image for Lambda instead of the more common .zip
# upload? Because xgboost/pandas/numpy contain compiled binary code, and a
# .zip built on your Mac/Windows laptop contains the WRONG binaries for
# Lambda's Linux servers - this is one of the most common "works on my
# machine, breaks in Lambda" mistakes. Building a Docker image instead
# guarantees the binaries match, because Docker builds for Linux either way.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

for repo in "$ECR_REPO_NAME" "${PROJECT_NAME}-lambda"; do
  if aws ecr describe-repositories --repository-names "$repo" --region "$AWS_REGION" >/dev/null 2>&1; then
    echo "ECR repository $repo already exists - skipping."
  else
    aws ecr create-repository --repository-name "$repo" --region "$AWS_REGION" >/dev/null
    echo "Created ECR repository: $repo"
  fi
done

echo ""
echo "Logging Docker in to ECR..."
aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "Docker is now authenticated against your ECR registry."
