resource "aws_security_group" "alb" {
  name        = "${var.project_name}-${var.environment}-alb-sg"
  description = "Public HTTP ingress to the PayFlow load balancer"
  vpc_id      = aws_vpc.main.id

  egress = []

  tags = {
    Name = "${var.project_name}-${var.environment}-alb-sg"
  }

}

resource "aws_security_group" "application" {
  name        = "${var.project_name}-${var.environment}-app-sg"
  description = "Private PayFlow application hosts"
  vpc_id      = aws_vpc.main.id

  egress = []

  tags = {
    Name = "${var.project_name}-${var.environment}-app-sg"
  }

}

resource "aws_security_group" "database" {
  name        = "${var.project_name}-${var.environment}-db-sg"
  description = "Private PostgreSQL access from PayFlow application hosts"
  vpc_id      = aws_vpc.main.id

  egress = []

  tags = {
    Name = "${var.project_name}-${var.environment}-db-sg"
  }
}

resource "aws_vpc_security_group_ingress_rule" "alb_http" {
  security_group_id = aws_security_group.alb.id
  description       = "Public HTTP for the learning environment"
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 80
  to_port           = 80
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "alb_to_application" {
  for_each = toset(["80", "8000", "8001"])

  security_group_id            = aws_security_group.alb.id
  description                  = "Forward ALB traffic to application target port ${each.key}"
  referenced_security_group_id = aws_security_group.application.id
  from_port                    = tonumber(each.key)
  to_port                      = tonumber(each.key)
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "application_from_alb" {
  for_each = toset(["80", "8000", "8001"])

  security_group_id            = aws_security_group.application.id
  description                  = "Allow ALB traffic on application target port ${each.key}"
  referenced_security_group_id = aws_security_group.alb.id
  from_port                    = tonumber(each.key)
  to_port                      = tonumber(each.key)
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "application_https" {
  security_group_id = aws_security_group.application.id
  description       = "Outbound HTTPS for ECR, CloudWatch, Systems Manager, and Secrets Manager"
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "application_to_database" {
  security_group_id            = aws_security_group.application.id
  description                  = "PostgreSQL connections to the private RDS instance"
  referenced_security_group_id = aws_security_group.database.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "database_from_application" {
  security_group_id            = aws_security_group.database.id
  description                  = "PostgreSQL connections from PayFlow application hosts only"
  referenced_security_group_id = aws_security_group.application.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}
