data "aws_ami" "ubuntu_24_04" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

data "aws_vpc" "default" {
  default = true
}

resource "aws_key_pair" "ragops" {
  key_name   = "${var.project_name}-key"
  public_key = var.ssh_public_key
}

resource "aws_security_group" "ragops_sg" {
  name        = "${var.project_name}-sg"
  description = "Restrict inbound traffic to SSH, HTTP, and HTTPS"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.allowed_ssh_cidr]
  }

  ingress {
    description = "HTTP via NGINX"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS via NGINX"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-sg"
  }
}

resource "aws_instance" "ragops_host" {
  ami                         = data.aws_ami.ubuntu_24_04.id
  instance_type               = var.instance_type
  key_name                    = aws_key_pair.ragops.key_name
  vpc_security_group_ids      = [aws_security_group.ragops_sg.id]
  associate_public_ip_address = true

  root_block_device {
    volume_size = 20
    volume_type = "gp3"
    encrypted   = true
  }

  ebs_block_device {
    device_name           = "/dev/sdf"
    volume_size           = var.data_volume_size_gb
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = false
  }

  user_data = <<-EOF
    #!/usr/bin/env bash
    set -euo pipefail
    apt-get update -y
    apt-get install -y docker.io docker-compose-v2 git ufw jq
    systemctl enable --now docker
    if [ -b /dev/nvme1n1 ] || [ -b /dev/xvdf ]; then
      DEV=$( [ -b /dev/nvme1n1 ] && echo /dev/nvme1n1 || echo /dev/xvdf )
      blkid "$DEV" || mkfs.ext4 "$DEV"
      mkdir -p /var/lib/ragops
      grep -q "/var/lib/ragops" /etc/fstab || echo "$DEV /var/lib/ragops ext4 defaults,nofail 0 2" >> /etc/fstab
      mount -a
    fi
  EOF

  tags = {
    Name    = "${var.project_name}-ubuntu-host"
    Project = var.project_name
  }
}
