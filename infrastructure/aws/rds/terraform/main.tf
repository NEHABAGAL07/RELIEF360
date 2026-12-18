# RELIEF360 (RESQ-X) — Reviewed Terraform Additive Ingress Template (DO NOT AUTO-APPLY)
# Adds ONLY individual /32 developer IPv4 rules to existing sg-095a9a57b7cbebb79 (resqx-rds-sg).
# Preserves all existing Security Group rules (uses standalone aws_vpc_security_group_ingress_rule).

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_vpc_security_group_ingress_rule" "developer_postgres_access" {
  for_each = var.developer_cidrs

  security_group_id = var.rds_security_group_id
  cidr_ipv4         = each.value.cidr_ipv4
  from_port         = 5432
  to_port           = 5432
  ip_protocol       = "tcp"
  description       = each.value.description

  tags = {
    Project   = "RELIEF360"
    ManagedBy = "Terraform-Phase3-Additive"
    Member    = each.key
  }
}

