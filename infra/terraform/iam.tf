data "aws_caller_identity" "current" {}

data "aws_ecr_repository" "auth_wallet" {
  name = "${var.project_name}-auth-wallet"
}

data "aws_ecr_repository" "transaction" {
  name = "${var.project_name}-transaction"
}

data "aws_ecr_repository" "fraud" {
  name = "${var.project_name}-fraud"
}

data "aws_ecr_repository" "migrate" {
  name = "${var.project_name}-migrate"
}

data "aws_ecr_repository" "frontend" {
  name = "${var.project_name}-frontend"
}

data "aws_ecr_image" "auth_wallet" {
  repository_name = data.aws_ecr_repository.auth_wallet.name
  image_tag       = var.ecr_image_tag
}

data "aws_ecr_image" "transaction" {
  repository_name = data.aws_ecr_repository.transaction.name
  image_tag       = var.ecr_image_tag
}

data "aws_ecr_image" "fraud" {
  repository_name = data.aws_ecr_repository.fraud.name
  image_tag       = var.ecr_image_tag
}

data "aws_ecr_image" "migrate" {
  repository_name = data.aws_ecr_repository.migrate.name
  image_tag       = var.ecr_image_tag
}

data "aws_ecr_image" "frontend" {
  repository_name = data.aws_ecr_repository.frontend.name
  image_tag       = var.ecr_image_tag
}

locals {
  payflow_ecr_repository_arns = [
    data.aws_ecr_repository.auth_wallet.arn,
    data.aws_ecr_repository.transaction.arn,
    data.aws_ecr_repository.fraud.arn,
    data.aws_ecr_repository.migrate.arn,
    data.aws_ecr_repository.frontend.arn,
  ]

  payflow_log_stream_arns = [
    for group in values(aws_cloudwatch_log_group.payflow) : "${group.arn}:*"
  ]
}

resource "aws_iam_role" "application" {
  name = "${var.project_name}-${var.environment}-ec2-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        Service = "ec2.amazonaws.com"
      }
    }]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-ec2-role"
  }
}

resource "aws_iam_role_policy" "application" {
  name = "${var.project_name}-${var.environment}-runtime-policy"
  role = aws_iam_role.application.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage",
        ]
        Resource = local.payflow_ecr_repository_arns
      },
      {
        Effect = "Allow"
        Action = ["secretsmanager:GetSecretValue"]
        Resource = [
          aws_secretsmanager_secret.application.arn,
          aws_db_instance.payflow.master_user_secret[0].secret_arn,
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:DescribeLogStreams",
          "logs:PutLogEvents",
        ]
        Resource = local.payflow_log_stream_arns
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.application.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "application" {
  name = "${var.project_name}-${var.environment}-instance-profile"
  role = aws_iam_role.application.name

  tags = {
    Name = "${var.project_name}-${var.environment}-instance-profile"
  }
}
