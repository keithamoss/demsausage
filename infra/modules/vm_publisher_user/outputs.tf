output "user_name" {
  description = "The publisher user's name, for creating its access key by hand."
  value       = aws_iam_user.this.name
}
