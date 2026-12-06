# A short-lived copy of the production backend for the sizing load test (doc 20
# D11; doc 15 §8a, rounds 103, 104, 140): a VM and a database host sized like
# production, loaded with A21's synthetic federal fixture. Only
# .github/workflows/loadtest-clone.yml applies it, and it destroys it in the
# same run. No real data ever goes in.

# The account's default VPC: the clone lives for an hour and needs nothing more.
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Ubuntu 24.04 LTS, which has the SSM agent installed.
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

# Throwaway secrets for a database of synthetic data. They live only in this
# root's state and the instances' user data, and go with the clone.
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "random_password" "django_secret_key" {
  length  = 50
  special = false
}

# --- Access: Session Manager only, no SSH keys or open SSH port ---

data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "clone" {
  name               = "loadtest-clone"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "clone_ssm" {
  role       = aws_iam_role.clone.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "clone" {
  name = "loadtest-clone"
  role = aws_iam_role.clone.name
}

# --- Network: only the CI runner reaches nginx; only the VM reaches Postgres ---

resource "aws_security_group" "vm" {
  name        = "loadtest-clone-vm"
  description = "Load test clone VM: HTTP from the Locust runner only"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "vm_http" {
  security_group_id = aws_security_group.vm.id
  cidr_ipv4         = var.locust_cidr
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

resource "aws_vpc_security_group_egress_rule" "vm_all" {
  security_group_id = aws_security_group.vm.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_security_group" "db" {
  name        = "loadtest-clone-db"
  description = "Load test clone database: Postgres from the clone VM only"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "db_postgres" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.vm.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_vpc_security_group_egress_rule" "db_all" {
  security_group_id = aws_security_group.db.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# --- The two hosts ---

resource "aws_instance" "db" {
  ami                         = data.aws_ssm_parameter.ubuntu.value
  instance_type               = var.db_instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.db.id]
  iam_instance_profile        = aws_iam_instance_profile.clone.name
  associate_public_ip_address = true # to pull images; no inbound rule allows the internet
  monitoring                  = true # one-minute CloudWatch metrics for the report

  user_data = templatefile("${path.module}/db.sh.tftpl", {
    db_password = random_password.db.result
  })

  root_block_device {
    volume_type = "gp3"
    volume_size = var.db_volume_gb
  }

  metadata_options {
    http_tokens = "required"
  }

  tags = { Name = "loadtest-clone-db" }
}

resource "aws_instance" "vm" {
  ami                         = data.aws_ssm_parameter.ubuntu.value
  instance_type               = var.vm_instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.vm.id]
  iam_instance_profile        = aws_iam_instance_profile.clone.name
  associate_public_ip_address = true
  monitoring                  = true

  user_data = templatefile("${path.module}/vm.sh.tftpl", {
    db_host           = aws_instance.db.private_ip
    db_password       = random_password.db.result
    django_image      = var.django_image
    django_secret_key = random_password.django_secret_key.result
    public_site_url   = var.public_site_url

    screenshot_election_name = var.screenshot_election_name
  })

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
  }

  metadata_options {
    http_tokens = "required"
  }

  tags = { Name = "loadtest-clone-vm" }
}
