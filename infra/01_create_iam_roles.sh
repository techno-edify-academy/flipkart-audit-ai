#!/usr/bin/env bash
# ============================================================================
# Creates the IAM roles AWS services need to act on your behalf.
# Run this ONCE. Safe to re-run (it checks if a role already exists first).
#
# What is an IAM role, in plain English? AWS services (Lambda, SageMaker,
# ECS) can't use YOUR login. A "role" is a limited set of permissions you
# hand to a specific service so it can do its job (e.g. "Lambda is allowed
# to read from this S3 bucket and write to this DynamoDB table") without
# ever having your actual credentials.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

create_role_if_missing() {
  local role_name=$1
  local trust_policy_file=$2
  if aws iam get-role --role-name "$role_name" >/dev/null 2>&1; then
    echo "IAM role $role_name already exists - skipping creation."
  else
    aws iam create-role \
      --role-name "$role_name" \
      --assume-role-policy-document "$(to_file_uri "$trust_policy_file")" \
      --description "Created for the $PROJECT_NAME demo (see AWS_PRODUCTION_DEPLOYMENT_GUIDE.md)"
    echo "Created IAM role: $role_name"
  fi
}

TMP_DIR=$(mktemp -d)

# --- 1. Lambda execution role ---
cat > "$TMP_DIR/lambda-trust.json" <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}
EOF
create_role_if_missing "$LAMBDA_ROLE_NAME" "$TMP_DIR/lambda-trust.json"
aws iam attach-role-policy --role-name "$LAMBDA_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam attach-role-policy --role-name "$LAMBDA_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess
aws iam attach-role-policy --role-name "$LAMBDA_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess
aws iam attach-role-policy --role-name "$LAMBDA_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaSQSQueueExecutionRole

# --- 2. SageMaker execution role ---
cat > "$TMP_DIR/sagemaker-trust.json" <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"sagemaker.amazonaws.com"},"Action":"sts:AssumeRole"}]}
EOF
create_role_if_missing "$SAGEMAKER_ROLE_NAME" "$TMP_DIR/sagemaker-trust.json"
aws iam attach-role-policy --role-name "$SAGEMAKER_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/AmazonSageMakerFullAccess
aws iam attach-role-policy --role-name "$SAGEMAKER_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/AmazonS3FullAccess

# --- 3. ECS task role (what the running container is allowed to do) ---
cat > "$TMP_DIR/ecs-trust.json" <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}
EOF
create_role_if_missing "$ECS_TASK_ROLE_NAME" "$TMP_DIR/ecs-trust.json"
aws iam attach-role-policy --role-name "$ECS_TASK_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/AmazonS3ReadOnlyAccess
aws iam attach-role-policy --role-name "$ECS_TASK_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/SecretsManagerReadWrite

# --- 4. ECS execution role (what AWS itself needs to LAUNCH your container -
#         pull the image, write logs - separate from what the container
#         itself is allowed to do) ---
create_role_if_missing "$ECS_EXECUTION_ROLE_NAME" "$TMP_DIR/ecs-trust.json"
aws iam attach-role-policy --role-name "$ECS_EXECUTION_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
aws iam attach-role-policy --role-name "$ECS_EXECUTION_ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/SecretsManagerReadWrite

rm -rf "$TMP_DIR"
echo ""
echo "All IAM roles ready."
