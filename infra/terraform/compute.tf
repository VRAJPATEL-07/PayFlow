data "aws_ami" "amazon_linux_2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.1-x86_64"]
  }

  filter {
    name   = "state"
    values = ["available"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

resource "aws_launch_template" "payflow" {
  name_prefix   = "${var.project_name}-${var.environment}-"
  image_id      = data.aws_ami.amazon_linux_2023.id
  instance_type = var.app_instance_type

  iam_instance_profile {
    name = aws_iam_instance_profile.application.name
  }

  vpc_security_group_ids = [aws_security_group.application.id]

  user_data = base64encode(templatefile("${path.module}/user_data.sh.tftpl", {
    account_id            = data.aws_caller_identity.current.account_id
    aws_region            = var.aws_region
    environment           = var.environment
    alb_dns_name          = aws_lb.payflow.dns_name
    database_name         = "payflow"
    database_host         = aws_db_instance.payflow.address
    database_secret       = aws_db_instance.payflow.master_user_secret[0].secret_arn
    application_secret    = aws_secretsmanager_secret.application.arn
    auth_wallet_image     = "${data.aws_ecr_repository.auth_wallet.repository_url}@${data.aws_ecr_image.auth_wallet.image_digest}"
    transaction_image     = "${data.aws_ecr_repository.transaction.repository_url}@${data.aws_ecr_image.transaction.image_digest}"
    fraud_image           = "${data.aws_ecr_repository.fraud.repository_url}@${data.aws_ecr_image.fraud.image_digest}"
    migrate_image         = "${data.aws_ecr_repository.migrate.repository_url}@${data.aws_ecr_image.migrate.image_digest}"
    frontend_image        = "${data.aws_ecr_repository.frontend.repository_url}@${data.aws_ecr_image.frontend.image_digest}"
    auth_log_group        = aws_cloudwatch_log_group.payflow["auth_wallet"].name
    transaction_log_group = aws_cloudwatch_log_group.payflow["transaction"].name
    fraud_log_group       = aws_cloudwatch_log_group.payflow["fraud"].name
    migrate_log_group     = aws_cloudwatch_log_group.payflow["migrate"].name
    frontend_log_group    = aws_cloudwatch_log_group.payflow["frontend"].name
  }))

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  block_device_mappings {
    device_name = data.aws_ami.amazon_linux_2023.root_device_name

    ebs {
      volume_size           = 20
      volume_type           = "gp3"
      encrypted             = true
      delete_on_termination = true
    }
  }

  monitoring {
    enabled = false
  }

  tag_specifications {
    resource_type = "instance"

    tags = {
      Name = "${var.project_name}-${var.environment}-app"
    }
  }

  tag_specifications {
    resource_type = "volume"

    tags = {
      Name = "${var.project_name}-${var.environment}-app"
    }
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-launch-template"
  }
}

resource "aws_autoscaling_group" "payflow" {
  name                      = "${var.project_name}-${var.environment}-app-asg"
  min_size                  = var.asg_min_size
  desired_capacity          = var.asg_desired_capacity
  max_size                  = var.asg_max_size
  health_check_type         = "ELB"
  health_check_grace_period = 900
  vpc_zone_identifier       = aws_subnet.private[*].id
  target_group_arns = [
    aws_lb_target_group.frontend.arn,
    aws_lb_target_group.auth_wallet.arn,
    aws_lb_target_group.transaction.arn,
  ]
  wait_for_capacity_timeout = "0"
  metrics_granularity       = "1Minute"
  enabled_metrics = [
    "GroupDesiredCapacity",
    "GroupInServiceInstances",
    "GroupMaxSize",
    "GroupMinSize",
    "GroupPendingInstances",
  ]

  launch_template {
    id      = aws_launch_template.payflow.id
    version = aws_launch_template.payflow.latest_version
  }

  instance_refresh {
    strategy = "Rolling"

    preferences {
      min_healthy_percentage = 100
      max_healthy_percentage = 200
      instance_warmup        = 300
    }
  }

  tag {
    key                 = "Name"
    value               = "${var.project_name}-${var.environment}-app"
    propagate_at_launch = true
  }

  tag {
    key                 = "Project"
    value               = var.project_name
    propagate_at_launch = true
  }

  tag {
    key                 = "Environment"
    value               = var.environment
    propagate_at_launch = true
  }

  tag {
    key                 = "ManagedBy"
    value               = "Terraform"
    propagate_at_launch = true
  }

  lifecycle {
    ignore_changes = [desired_capacity]
  }
}

resource "aws_autoscaling_policy" "cpu_target" {
  name                   = "${var.project_name}-${var.environment}-cpu-target"
  autoscaling_group_name = aws_autoscaling_group.payflow.name
  policy_type            = "TargetTrackingScaling"

  estimated_instance_warmup = 300

  target_tracking_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }

    target_value = 60
  }
}
