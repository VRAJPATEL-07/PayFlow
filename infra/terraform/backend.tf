
terraform {
  backend "s3" {
    bucket       = "payflow-terraform-state-156676312659"
    key          = "payflow/dev/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true
  }
}
