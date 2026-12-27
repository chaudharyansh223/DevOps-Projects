resource "aws_dynamodb_table" "terra-dynamo_table" {
  name         = var.dynamo_table
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = var.hash_key
  attribute {
    name = var.hash_key
    type = "S"
  }
  tags = {
    name        = var.dynamo_table
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}
