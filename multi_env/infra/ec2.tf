resource "aws_instance" "terra_ec2" {
  for_each                    = toset(var.instance_names)
  ami                         = "ami-0abcdef1234567890"
  instance_type               = var.instance_type
  key_name                    = aws_key_pair.terra_key_pair.key_name
  vpc_security_group_ids      = ["${aws_security_group.terra_sg.id}"]
  subnet_id                   = aws_subnet.terra_subnet.id
  associate_public_ip_address = true
  tags = {
    name        = each.key
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
  root_block_device {
    volume_size = var.ebs_vol_size
    volume_type = var.ebs_vol_type
  }
}
