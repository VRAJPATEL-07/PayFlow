resource "aws_secretsmanager_secret" "application" {
  name                    = "${var.project_name}/${var.environment}/application"
  description             = "PayFlow JWT signing key and restricted application DB password; populate outside Terraform"
  recovery_window_in_days = 7

  tags = {
    Name = "${var.project_name}-${var.environment}-application-secrets"
  }
}
