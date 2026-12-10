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

output "ssh_command" {
  value = "ssh -i <path-to-private-key> ubuntu@${aws_eip.web.public_ip}"
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.id
}
