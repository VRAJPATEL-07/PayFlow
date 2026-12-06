output "vpc_id" {
  description = "PayFlow VPC ID"
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "IDs of public subnets"
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "IDs of private subnets"
  value       = aws_subnet.private[*].id
}

output "internet_gateway_id" {
  description = "PayFlow Internet Gateway ID"
  value       = aws_internet_gateway.main.id
}

output "nat_gateway_id" {
  description = "Shared NAT Gateway for private subnet egress"
  value       = aws_nat_gateway.main.id
}

output "nat_gateway_public_ip" {
  description = "Elastic IP address assigned to the shared NAT Gateway"
  value       = aws_eip.nat.public_ip
}

output "load_balancer_dns_name" {
  description = "Public DNS name of the PayFlow Application Load Balancer"
  value       = aws_lb.payflow.dns_name
}

output "application_url" {
  description = "HTTP URL for the PayFlow frontend"
  value       = "http://${aws_lb.payflow.dns_name}"
}

output "autoscaling_group_name" {
  description = "PayFlow application Auto Scaling Group"
  value       = aws_autoscaling_group.payflow.name
}

output "database_endpoint" {
  description = "Private RDS PostgreSQL endpoint"
  value       = aws_db_instance.payflow.address
}

output "database_port" {
  description = "RDS PostgreSQL port"
  value       = aws_db_instance.payflow.port
}

output "application_secret_arn" {
  description = "Secrets Manager secret ARN for the JWT key and app DB password (value is not managed by Terraform)"
  value       = aws_secretsmanager_secret.application.arn
}

output "cloudwatch_log_group_names" {
  description = "PayFlow application and instance log groups"
  value       = { for key, group in aws_cloudwatch_log_group.payflow : key => group.name }
}