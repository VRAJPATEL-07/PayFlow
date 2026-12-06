locals {
  payflow_log_groups = {
    auth_wallet = "/payflow/${var.environment}/auth-wallet"
    transaction = "/payflow/${var.environment}/transaction"
    fraud       = "/payflow/${var.environment}/fraud"
    migrate     = "/payflow/${var.environment}/migrate"
    frontend    = "/payflow/${var.environment}/frontend"
    bootstrap   = "/payflow/${var.environment}/ec2-bootstrap"
  }

  payflow_target_groups = {
    frontend    = aws_lb_target_group.frontend
    auth_wallet = aws_lb_target_group.auth_wallet
    transaction = aws_lb_target_group.transaction
  }
}

resource "aws_cloudwatch_log_group" "payflow" {
  for_each = local.payflow_log_groups

  name              = each.value
  retention_in_days = var.log_retention_days

  tags = {
    Name = each.value
  }
}
