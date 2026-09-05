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
