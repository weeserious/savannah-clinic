variable "region" {
  type    = string
  default = "af-south-1"
}

variable "availability_zone" {
  type    = string
  default = "af-south-1a"
}

variable "instance_type" {
  type        = string
  default     = "t3.small"
  description = "2 GB RAM. Check your plan allows it; the Free plan limits instance types."
}

variable "name_prefix" {
  type    = string
  default = "sav"
}

variable "github_repo" {
  type        = string
  default     = "weeserious/savannah-clinic"
  description = "owner/repo allowed to deploy from GitHub Actions"
}

variable "enable_ssh" {
  type        = bool
  default     = true
  description = "Open port 22 to ssh_cidr. On by default: the VM hosts several sites that are managed over SSH."
}

variable "ssh_cidr" {
  type        = string
  default     = null
  description = "Your public IPv4 as a /32, for example 203.0.113.7/32. Required while enable_ssh = true."
  validation {
    condition     = var.ssh_cidr != "0.0.0.0/0"
    error_message = "SSH must not be open to the whole internet."
  }
}

variable "ssh_public_key" {
  type        = string
  description = "Contents of your .pub key file (public, not secret)."
}

variable "github_owner_id" {
  type        = string
  default     = "111310003"
  description = "Numeric GitHub account ID, from the OIDC token's sub claim"
}

variable "github_repo_id" {
  type        = string
  default     = "1484814560"
  description = "Numeric GitHub repository ID, from the OIDC token's sub claim"
}