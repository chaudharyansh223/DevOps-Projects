resource "aws_s3_bucket" "terra_bucket" {
  bucket = var.bucket
  tags = {
    name        = var.bucket
    Environment = var.environment
    ManagedBy   = "Teraaform"
  }
}
