#!/usr/bin/env bash
# ============================================================================
# TEARS DOWN EVERYTHING this guide created, so nothing keeps billing you.
#
# Run this as soon as you're done demoing/practising. The Application Load
# Balancer, Fargate service, and NAT-less networking here cost roughly
# $0.75-$1.50/day if left running - not huge, but it adds up, and it's easy
# to forget about a demo project after an interview. There is no
# undo for this script - it deletes real resources.
# ============================================================================
source "$(dirname "$0")/00_config.sh"

read -p "This will DELETE all AWS resources for '$PROJECT_NAME' in $AWS_REGION. Type 'yes' to continue: " CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Cancelled - nothing was deleted."
  exit 0
fi

echo "1/10 Deleting ECS service..."
aws ecs update-service --cluster "$ECS_CLUSTER_NAME" --service "$ECS_SERVICE_NAME" --desired-count 0 --region "$AWS_REGION" >/dev/null 2>&1 || true
aws ecs delete-service --cluster "$ECS_CLUSTER_NAME" --service "$ECS_SERVICE_NAME" --force --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "2/10 Deleting ECS cluster..."
aws ecs delete-cluster --cluster "$ECS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "3/10 Deleting load balancer + target group..."
ALB_ARN=$(aws elbv2 describe-load-balancers --names "${PROJECT_NAME}-alb" --region "$AWS_REGION" --query 'LoadBalancers[0].LoadBalancerArn' --output text 2>/dev/null)
if [ "$ALB_ARN" != "None" ] && [ -n "$ALB_ARN" ]; then
  LISTENER_ARN=$(aws elbv2 describe-listeners --load-balancer-arn "$ALB_ARN" --region "$AWS_REGION" --query 'Listeners[0].ListenerArn' --output text 2>/dev/null)
  [ -n "$LISTENER_ARN" ] && [ "$LISTENER_ARN" != "None" ] && aws elbv2 delete-listener --listener-arn "$LISTENER_ARN" --region "$AWS_REGION" >/dev/null 2>&1
  aws elbv2 delete-load-balancer --load-balancer-arn "$ALB_ARN" --region "$AWS_REGION" >/dev/null 2>&1
  echo "  Waiting for load balancer deletion to finish (~1-2 min) before removing its security group..."
  sleep 60
fi
TG_ARN=$(aws elbv2 describe-target-groups --names "${PROJECT_NAME}-tg" --region "$AWS_REGION" --query 'TargetGroups[0].TargetGroupArn' --output text 2>/dev/null)
[ -n "$TG_ARN" ] && [ "$TG_ARN" != "None" ] && aws elbv2 delete-target-group --target-group-arn "$TG_ARN" --region "$AWS_REGION" >/dev/null 2>&1

echo "4/10 Deleting security group..."
SG_ID=$(aws ec2 describe-security-groups --filters Name=group-name,Values="${PROJECT_NAME}-api-sg" --region "$AWS_REGION" --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null)
[ -n "$SG_ID" ] && [ "$SG_ID" != "None" ] && aws ec2 delete-security-group --group-id "$SG_ID" --region "$AWS_REGION" >/dev/null 2>&1

echo "5/10 Deleting Lambda function and its SQS trigger..."
aws lambda delete-function --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "6/10 Deleting SQS queues..."
QUEUE_URL=$(cat "$(dirname "$0")/.queue_url" 2>/dev/null || true)
[ -n "$QUEUE_URL" ] && aws sqs delete-queue --queue-url "$QUEUE_URL" --region "$AWS_REGION" >/dev/null 2>&1
DLQ_URL=$(aws sqs get-queue-url --queue-name "${SQS_QUEUE_NAME}-dlq" --region "$AWS_REGION" --query QueueUrl --output text 2>/dev/null)
[ -n "$DLQ_URL" ] && [ "$DLQ_URL" != "None" ] && aws sqs delete-queue --queue-url "$DLQ_URL" --region "$AWS_REGION" >/dev/null 2>&1

echo "7/10 Deleting DynamoDB table..."
aws dynamodb delete-table --table-name "$DYNAMODB_TABLE" --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "8/10 Deleting ECR repositories (and all images in them)..."
aws ecr delete-repository --repository-name "$ECR_REPO_NAME" --force --region "$AWS_REGION" >/dev/null 2>&1 || true
aws ecr delete-repository --repository-name "${PROJECT_NAME}-lambda" --force --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "9/10 Deleting S3 bucket (and everything in it)..."
aws s3 rb "s3://$S3_BUCKET" --force --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "10/10 Deleting secret and IAM roles..."
aws secretsmanager delete-secret --secret-id "$SECRET_NAME" --force-delete-without-recovery --region "$AWS_REGION" >/dev/null 2>&1 || true
for role in "$LAMBDA_ROLE_NAME" "$SAGEMAKER_ROLE_NAME" "$ECS_TASK_ROLE_NAME" "$ECS_EXECUTION_ROLE_NAME"; do
  for policy_arn in $(aws iam list-attached-role-policies --role-name "$role" --query 'AttachedPolicies[].PolicyArn' --output text 2>/dev/null); do
    aws iam detach-role-policy --role-name "$role" --policy-arn "$policy_arn" >/dev/null 2>&1
  done
  aws iam delete-role --role-name "$role" >/dev/null 2>&1 || true
done

rm -f "$(dirname "$0")"/.queue_arn "$(dirname "$0")"/.queue_url "$(dirname "$0")"/.api_ecr_uri \
      "$(dirname "$0")"/.lambda_ecr_uri "$(dirname "$0")"/.task-definition.json

echo ""
echo "==============================================================="
echo "Cleanup complete. Double-check the AWS Billing Console"
echo "(https://console.aws.amazon.com/billing/home) in a day or two"
echo "to confirm no charges are still accruing for '$PROJECT_NAME'."
echo "==============================================================="
