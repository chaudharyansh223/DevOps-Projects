resource "aws_security_group" "terra_sg" {
  name        = var.security_group
  description = "configuring sg rule"
  dynamic "ingress" {
    for_each = var.ports
    iterator = port
    content {
      description      = "allow ${port.key} traffic"
      from_port        = port.value
      to_port          = port.value
      protocol         = "tcp"
      cidr_blocks      = ["0.0.0.0/0"]
      ipv6_cidr_blocks = ["::/0"]
    }
  }
  egress {
    description      = "configure outbound rules"
    from_port        = 0
    to_port          = 0
    protocol         = -1
    cidr_blocks      = ["0.0.0.0/0"]
    ipv6_cidr_blocks = ["::/0"]
  }

}
