resource "aws_vpc" "terra_vpc" {
    cidr_block = "172.17.0.0/16"
    enable_dns_hostnames = true
    enable_dns_support = true
    tags = {
      name = var.vpc
      Environment = var.environment
      ManagedBy = "Terraform"
    }
}

resource "aws_subnet" "terra_subnet" {
  cidr_block = "172.17.0.0/20"
  vpc_id = aws_vpc.terra_vpc.id
  tags = {
    name = var.subnet
    Environment = var.environment
    ManagedBy = "Terraform"
  }
}
resource "aws_internet_gateway" "terra_igw" {
  vpc_id = aws_vpc.terra_vpc.id
  tags = {
    name = var.igw
    Environment = var.environment
    ManagedBy = "Terraform"
  }
}
resource "aws_route_table" "terra_route_table" {
  vpc_id = aws_vpc.terra_vpc.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.terra_igw.id
  }
  tags = {
    name = var.route_table
    Environment = var.environment
    ManagedBy = "Terraform"
  }
}
resource "aws_route_table_association" "terra_assocation" {
  subnet_id = aws_subnet.terra_subnet.id
  route_table_id = aws_route_table.terra_route_table.id  
}
