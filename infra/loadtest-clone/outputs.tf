output "vm_public_ip" {
  description = "Where Locust sends its requests (port 80). Not secret: the clone is reachable only from the runner and is destroyed in the same run."
  value       = aws_instance.vm.public_ip
}

output "vm_instance_id" {
  description = "For the CloudWatch figures in the report, and Session Manager."
  value       = aws_instance.vm.id
}

output "db_instance_id" {
  description = "For the CloudWatch figures in the report, and Session Manager."
  value       = aws_instance.db.id
}
