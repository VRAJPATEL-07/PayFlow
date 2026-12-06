resource "aws_db_subnet_group" "payflow" {
  name        = "${var.project_name}-${var.environment}-db-subnets"
  description = "Private subnets for PayFlow PostgreSQL"
  subnet_ids  = aws_subnet.private[*].id

  tags = {
    Name = "${var.project_name}-${var.environment}-db-subnets"
  }
}

resource "aws_db_instance" "payflow" {
  identifier                  = "${var.project_name}-${var.environment}-postgres"
  engine                      = "postgres"
  engine_version              = var.db_engine_version
  instance_class              = var.db_instance_class
  allocated_storage           = var.db_allocated_storage
  storage_type                = "gp3"
  storage_encrypted           = true
  db_name                     = "payflow"
  username                    = "payflow"
  manage_master_user_password = true
  port                        = 5432
  availability_zone           = var.availability_zones[1]
  publicly_accessible         = false
  multi_az                    = false
  backup_retention_period     = 1
  copy_tags_to_snapshot       = true
  auto_minor_version_upgrade  = true
  deletion_protection         = true
  skip_final_snapshot         = false
  final_snapshot_identifier   = "${var.project_name}-${var.environment}-postgres-${var.db_final_snapshot_suffix}"

  db_subnet_group_name   = aws_db_subnet_group.payflow.name
  vpc_security_group_ids = [aws_security_group.database.id]

  tags = {
    Name = "${var.project_name}-${var.environment}-postgres"
  }
}
