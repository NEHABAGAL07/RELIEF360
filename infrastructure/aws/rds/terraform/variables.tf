variable "aws_region" {
  description = "AWS region hosting resqx-db."
  type        = string
  default     = "ap-south-1"
}

variable "rds_security_group_id" {
  description = "Existing RDS security group ID (resqx-rds-sg)."
  type        = string
  default     = "sg-095a9a57b7cbebb79"
}

variable "developer_cidrs" {
  description = "Map of approved team members to single-host /32 IPv4 CIDRs only."
  type = map(object({
    cidr_ipv4   = string
    description = string
  }))
  default = {}

  validation {
    condition = alltrue([
      for _, rule in var.developer_cidrs :
      can(regex("^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$", rule.cidr_ipv4)) &&
      rule.cidr_ipv4 != "0.0.0.0/32"
    ])
    error_message = "Every developer CIDR MUST be a valid non-zero single-host /32 IPv4 CIDR (never broad ranges)."
  }
}

