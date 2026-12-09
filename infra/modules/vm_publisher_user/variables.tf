variable "env" {
  description = "Environment name, used in the user's name: staging or production."
  type        = string
}

variable "data_bucket_arn" {
  description = "ARN of that environment's data bucket, the only bucket the user may touch."
  type        = string
}
