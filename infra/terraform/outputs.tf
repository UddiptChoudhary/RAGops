output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.ragops_host.id
}

output "public_ip" {
  description = "Public IP address of the RAGOps Ubuntu host"
  value       = aws_instance.ragops_host.public_ip
}

output "ssh_command" {
  description = "SSH command to administer the host"
  value       = "ssh ubuntu@${aws_instance.ragops_host.public_ip}"
}
