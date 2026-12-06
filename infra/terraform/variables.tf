variable "project_name" {
  description = "Name of the project"
  type        = string
  default     = "payflow"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "dev"
}

variable "aws_region" {
  description = "AWS deployment region"
  type        = string
  default     = "ap-south-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the PayFlow VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "Availability zones for high availability"
  type        = list(string)
  default     = ["ap-south-1a", "ap-south-1b"]
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets"
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets"
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
}

variable "ecr_image_tag" {
  description = "Existing tag to deploy from all PayFlow ECR repositories"
  type        = string
  default     = "latest"
}

variable "app_instance_type" {
  description = "EC2 instance type for the PayFlow application hosts"
  type        = string
  default     = "t3.small"
}

variable "asg_min_size" {
  description = "Minimum number of application instances"
  type        = number
  default     = 2
}

variable "asg_desired_capacity" {
  description = "Desired number of application instances"
  type        = number
  default     = 2
}

variable "asg_max_size" {
  description = "Maximum number of application instances"
  type        = number
  default     = 4
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class"
  type        = string
  default     = "db.t4g.micro"
}

variable "db_engine_version" {
  description = "PostgreSQL major/minor version for RDS"
  type        = string
  default     = "16.16"
}

variable "db_final_snapshot_suffix" {
  description = "Suffix for the RDS final snapshot identifier; change it if that identifier already exists"
  type        = string
  default     = "final"
}

variable "db_allocated_storage" {
  description = "Initial encrypted gp3 RDS storage size in GiB"
  type        = number
  default     = 20
}

variable "log_retention_days" {
  description = "CloudWatch log retention period"
  type        = number
  default     = 7
}