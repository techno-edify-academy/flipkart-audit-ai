#!/usr/bin/env bash
# ============================================================================
# CENTRAL CONFIG - edit the values in this file once, then every other
# script in this infra/ folder reads them automatically. Do not rename the
# variables.
# ============================================================================

# Pick an AWS region close to you. Mumbai (ap-south-1) is a sensible default
# if you're in India; use us-east-1 if you're in the US.
export AWS_REGION="ap-south-1"

# A short, all-lowercase, no-spaces name for this project. It gets used as
# a prefix for every AWS resource name, and S3 bucket names must be
# GLOBALLY unique across ALL of AWS - so this script appends your AWS
# account ID automatically to keep bucket names unique to you.
export PROJECT_NAME="flipkart-audit-ai"

# --- Everything below this line is derived automatically. Don't edit. ---
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

if [ -z "$AWS_ACCOUNT_ID" ]; then
  echo "ERROR: could not determine your AWS account ID."
  echo "Run 'aws configure' first (see Part 3 of the deployment guide) and try again."
  exit 1
fi

export S3_BUCKET="${PROJECT_NAME}-${AWS_ACCOUNT_ID}"
export DYNAMODB_TABLE="${PROJECT_NAME}-transaction-scores"
export SQS_QUEUE_NAME="${PROJECT_NAME}-transaction-events"
export ECR_REPO_NAME="${PROJECT_NAME}-api"
export LAMBDA_FUNCTION_NAME="${PROJECT_NAME}-anomaly-scorer"
export ECS_CLUSTER_NAME="${PROJECT_NAME}-cluster"
export ECS_SERVICE_NAME="${PROJECT_NAME}-api-service"
export SECRET_NAME="${PROJECT_NAME}/openai-api-key"
export LAMBDA_ROLE_NAME="${PROJECT_NAME}-lambda-role"
export SAGEMAKER_ROLE_NAME="${PROJECT_NAME}-sagemaker-role"
export ECS_TASK_ROLE_NAME="${PROJECT_NAME}-ecs-task-role"
export ECS_EXECUTION_ROLE_NAME="${PROJECT_NAME}-ecs-execution-role"

echo "Config loaded:"
echo "  AWS_REGION      = $AWS_REGION"
echo "  AWS_ACCOUNT_ID  = $AWS_ACCOUNT_ID"
echo "  S3_BUCKET       = $S3_BUCKET"

# Converts a local filesystem path into a "file://" URI safe to pass to the
# AWS CLI. Plain "file:///tmp/..." breaks under Git Bash on Windows: aws.exe
# is a native Windows program (not MSYS2-aware), and Git Bash's automatic
# path translation only rewrites an argument that itself STARTS with "/" -
# it does not reach into the middle of a "file://..." string to translate
# the path embedded there, so aws.exe receives that string completely
# unconverted and can't find the file. cygpath (bundled with Git Bash)
# resolves the real, absolute Windows path first, which aws.exe can then
# actually open. On Mac/Linux, cygpath doesn't exist, so this just falls
# back to a plain "file://<path>", which already works fine there.
to_file_uri() {
  if command -v cygpath >/dev/null 2>&1; then
    echo "file://$(cygpath -m "$1")"
  else
    echo "file://$1"
  fi
}

# Retries a command up to 3 times with a short pause between attempts.
# Used around "docker push", which can hit a transient network timeout
# partway through uploading a large image layer, especially on a slower or
# less stable connection. Safe to retry: Docker registries skip layers
# that already uploaded successfully, so a retry only re-attempts the
# layer(s) that actually failed, not the whole image.
retry() {
  local max_attempts=3
  local attempt=1
  until "$@"; do
    if [ "$attempt" -ge "$max_attempts" ]; then
      echo "Command failed after $max_attempts attempts: $*"
      return 1
    fi
    echo "Attempt $attempt failed - retrying in 5s (this is normal for a large push over a slow connection)..."
    attempt=$((attempt + 1))
    sleep 5
  done
}
