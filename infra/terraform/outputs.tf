output "web_ip" {
  value = aws_eip.web.public_ip
}

output "instance_id" {
  value = aws_instance.web.id
}

output "artifact_bucket" {
  value = aws_s3_bucket.artifacts.id
}

output "deployer_role_arn" {
  value = aws_iam_role.deployer.arn
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.id
}

output "ssh_command" {
  value = var.enable_ssh ? "ssh -i <path-to-private-key> ubuntu@${aws_eip.web.public_ip}" : "SSH is closed (enable_ssh = false). Use ssm_shell_command."
}

# Alternative way in that needs no open port (AWS CLI + Session Manager plugin).
output "ssm_shell_command" {
  value = "aws ssm start-session --region ${var.region} --target ${aws_instance.web.id}"
}
