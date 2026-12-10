variable "aws_region" {
  description = "AWS region for the RAGOps Ubuntu host"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Resource name prefix"
  type        = string
  default     = "ragops"
}

variable "instance_type" {
  description = "EC2 instance type for running RAGOps Docker Compose stack"
  type        = string
  default     = "t3.medium"
}

variable "ssh_public_key" {
  description = "SSH public key for administrative access"
  type        = string
}

variable "allowed_ssh_cidr" {
  description = "CIDR block permitted to reach SSH port 22"
  type        = string
  default     = "0.0.0.0/0"
}

variable "data_volume_size_gb" {
  description = "Persistent EBS volume size in GiB for FAISS indexes and uploads"
  type        = number
  default     = 20
}
