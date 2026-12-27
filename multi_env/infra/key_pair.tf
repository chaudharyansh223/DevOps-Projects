resource "aws_key_pair" "terra_key_pair" {
  key_name   = var.key_pair
  public_key = file("${path.module}/../../id_rsa.pub")
  tags = {
    name        = "${var.environment}"
    Environment = "${var.environment}"
    ManagedBy   = "Terraform"
  }
}
