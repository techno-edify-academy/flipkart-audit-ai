#!/usr/bin/env bash
# ============================================================================
# Deploys the FastAPI service (document classifier + RAG assistant) as an
# ECS Fargate service sitting behind a public Application Load Balancer.
#
# "Fargate" means you never manage a server - AWS runs your container on
# infrastructure it manages. You just say "run this image, with this much
# CPU/memory" and it handles the rest.
#
# For simplicity this uses your AWS account's DEFAULT VPC (every new AWS
# account has one already) instead of creating a custom network from
# scratch - that is an advanced topic intentionally left out of this guide.
# ============================================================================
set -e
source "$(dirname "$0")/00_config.sh"

API_ECR_URI=$(cat "$(dirname "$0")/.api_ecr_uri" 2>/dev/null || true)
if [ -z "$API_ECR_URI" ]; then
  echo "ERROR: infra/.api_ecr_uri not found. Run infra/07_build_and_push_api_image.sh first."
  exit 1
fi

SECRET_ARN=$(aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --region "$AWS_REGION" --query ARN --output text)

echo "Looking up your default VPC and subnets..."
VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --region "$AWS_REGION" --query 'Vpcs[0].VpcId' --output text)
SUBNET_IDS=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC_ID" --region "$AWS_REGION" --query 'Subnets[].SubnetId' --output text | tr '\t' ',')
SUBNET_1=$(echo "$SUBNET_IDS" | cut -d',' -f1)
SUBNET_2=$(echo "$SUBNET_IDS" | cut -d',' -f2)

echo "  VPC: $VPC_ID"
echo "  Subnets: $SUBNET_1, $SUBNET_2"

echo "Creating security group for the service..."
SG_NAME="${PROJECT_NAME}-api-sg"
SG_ID=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$SG_NAME" Name=vpc-id,Values="$VPC_ID" \
  --region "$AWS_REGION" --query 'SecurityGroups[0].GroupId' --output text 2>/dev/null)
if [ "$SG_ID" == "None" ] || [ -z "$SG_ID" ]; then
  SG_ID=$(aws ec2 create-security-group --group-name "$SG_NAME" \
    --description "Flipkart audit AI API service" --vpc-id "$VPC_ID" --region "$AWS_REGION" --query GroupId --output text)
  aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 80 --cidr 0.0.0.0/0 --region "$AWS_REGION" >/dev/null
  aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 8000 --cidr 0.0.0.0/0 --region "$AWS_REGION" >/dev/null
  echo "  Created security group: $SG_ID (allows inbound HTTP on 80 and 8000)"
else
  echo "  Reusing existing security group: $SG_ID"
fi

echo "Creating the Application Load Balancer (takes ~2 minutes to become active)..."
ALB_ARN=$(aws elbv2 describe-load-balancers --names "${PROJECT_NAME}-alb" --region "$AWS_REGION" \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text 2>/dev/null)
if [ "$ALB_ARN" == "None" ] || [ -z "$ALB_ARN" ]; then
  ALB_ARN=$(aws elbv2 create-load-balancer --name "${PROJECT_NAME}-alb" \
    --subnets "$SUBNET_1" "$SUBNET_2" --security-groups "$SG_ID" \
    --region "$AWS_REGION" --query 'LoadBalancers[0].LoadBalancerArn' --output text)
fi

TG_ARN=$(aws elbv2 describe-target-groups --names "${PROJECT_NAME}-tg" --region "$AWS_REGION" \
  --query 'TargetGroups[0].TargetGroupArn' --output text 2>/dev/null)
if [ "$TG_ARN" == "None" ] || [ -z "$TG_ARN" ]; then
  TG_ARN=$(aws elbv2 create-target-group --name "${PROJECT_NAME}-tg" \
    --protocol HTTP --port 8000 --vpc-id "$VPC_ID" --target-type ip \
    --health-check-path /health --health-check-interval-seconds 30 \
    --region "$AWS_REGION" --query 'TargetGroups[0].TargetGroupArn' --output text)
fi

LISTENER_ARN=$(aws elbv2 describe-listeners --load-balancer-arn "$ALB_ARN" --region "$AWS_REGION" \
  --query 'Listeners[0].ListenerArn' --output text 2>/dev/null)
if [ "$LISTENER_ARN" == "None" ] || [ -z "$LISTENER_ARN" ]; then
  aws elbv2 create-listener --load-balancer-arn "$ALB_ARN" --protocol HTTP --port 80 \
    --default-actions "Type=forward,TargetGroupArn=$TG_ARN" --region "$AWS_REGION" >/dev/null
fi

echo "Waiting for the load balancer to become active..."
aws elbv2 wait load-balancer-available --load-balancer-arns "$ALB_ARN" --region "$AWS_REGION"

echo "Creating the ECS cluster..."
aws ecs create-cluster --cluster-name "$ECS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1 || true

echo "Registering the task definition..."
TASK_DEF_JSON=$(cat <<EOF
{
  "family": "${PROJECT_NAME}-api-task",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "512",
  "memory": "1024",
  "executionRoleArn": "arn:aws:iam::${AWS_ACCOUNT_ID}:role/${ECS_EXECUTION_ROLE_NAME}",
  "taskRoleArn": "arn:aws:iam::${AWS_ACCOUNT_ID}:role/${ECS_TASK_ROLE_NAME}",
  "containerDefinitions": [
    {
      "name": "${PROJECT_NAME}-api",
      "image": "${API_ECR_URI}:latest",
      "portMappings": [{"containerPort": 8000, "protocol": "tcp"}],
      "secrets": [
        {"name": "OPENAI_API_KEY", "valueFrom": "${SECRET_ARN}:OPENAI_API_KEY::"}
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/${PROJECT_NAME}-api",
          "awslogs-region": "${AWS_REGION}",
          "awslogs-create-group": "true",
          "awslogs-stream-prefix": "ecs"
        }
      }
    }
  ]
}
EOF
)
echo "$TASK_DEF_JSON" > "$(dirname "$0")/.task-definition.json"
aws ecs register-task-definition --cli-input-json "$(to_file_uri "$(dirname "$0")/.task-definition.json")" --region "$AWS_REGION" >/dev/null

echo "Creating (or updating) the ECS service..."
if aws ecs describe-services --cluster "$ECS_CLUSTER_NAME" --services "$ECS_SERVICE_NAME" --region "$AWS_REGION" \
   --query 'services[0].status' --output text 2>/dev/null | grep -q ACTIVE; then
  aws ecs update-service --cluster "$ECS_CLUSTER_NAME" --service "$ECS_SERVICE_NAME" \
    --task-definition "${PROJECT_NAME}-api-task" --force-new-deployment --region "$AWS_REGION" >/dev/null
  echo "  Updated existing service to the latest task definition."
else
  aws ecs create-service \
    --cluster "$ECS_CLUSTER_NAME" \
    --service-name "$ECS_SERVICE_NAME" \
    --task-definition "${PROJECT_NAME}-api-task" \
    --desired-count 1 \
    --launch-type FARGATE \
    --network-configuration "awsvpcConfiguration={subnets=[$SUBNET_1,$SUBNET_2],securityGroups=[$SG_ID],assignPublicIp=ENABLED}" \
    --load-balancers "targetGroupArn=$TG_ARN,containerName=${PROJECT_NAME}-api,containerPort=8000" \
    --region "$AWS_REGION" >/dev/null
  echo "  Created new service."
fi

ALB_DNS=$(aws elbv2 describe-load-balancers --load-balancer-arns "$ALB_ARN" --region "$AWS_REGION" \
  --query 'LoadBalancers[0].DNSName' --output text)

echo ""
echo "==============================================================="
echo "Service deploying. It takes 2-3 minutes for the first task to"
echo "pass its health check and start receiving traffic."
echo ""
echo "Your public API URL will be:  http://${ALB_DNS}"
echo ""
echo "Test it once it's up:"
echo "  curl http://${ALB_DNS}/health"
echo "==============================================================="
