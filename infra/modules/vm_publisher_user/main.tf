# The IAM user the VM's publishing job (Django RQ) uses to write published files
# to one environment's data bucket (doc 15 §7.4; doc 20 D4). No access key here:
# the maintainer creates it by hand, so it never sits in Terraform state
# (round 150).

resource "aws_iam_user" "this" {
  name = "demsausage-publisher-${var.env}"
}

data "aws_iam_policy_document" "this" {
  statement {
    sid       = "ListDataBucket"
    actions   = ["s3:ListBucket"]
    resources = [var.data_bucket_arn]
  }

  statement {
    sid       = "ReadWriteDataObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${var.data_bucket_arn}/*"]
  }
}

resource "aws_iam_user_policy" "this" {
  name   = "data-bucket-publish"
  user   = aws_iam_user.this.name
  policy = data.aws_iam_policy_document.this.json
}
