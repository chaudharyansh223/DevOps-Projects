module "dev" {
  source         = "./infra"
  environment    = "dev"
  key_pair       = "dev-key_pair"
  ebs_vol_size   = 8
  ebs_vol_type   = "gp3"
  security_group = "dev-sg"
  ports = {
    "http"  = 80,
    "https" = 443,
    "ssh"   = 22,
    "mysql" = 3306,
    "ftp"   = 23,
    "dns"   = 53
  }
  instance_type  = "t2.micro"
  instance_names = ["ec2-1", "ec2-2"]
  vpc = "dev-vpc"
  subnet = "dev-subnet"
  route_table = "dev-route-table"
  igw = "dev-igw"
}
module "prod" {
  source         = "./infra"
  environment    = "prod"
  key_pair       = "pro-key_pair"
  ebs_vol_size   = 8
  ebs_vol_type   = "gp3"
  security_group = "prod-sg"
  ports = {
    "http"  = 80,
    "https" = 443,
    "ssh"   = 22,
    "mysql" = 3306,
    "ftp"   = 23,
    "dns"   = 53
  }
  instance_type  = "t3.micro"
  instance_names = ["ec2-1", "ec2-2"]
  vpc = "prod-vpc"
  subnet = "prod-subnet"
  route_table = "prod-route-table"
  igw = "prod-igw"
}
module "staging" {
  source         = "./infra"
  environment    = "staging"
  key_pair       = "staging-key_pair"
  ebs_vol_size   = 8
  ebs_vol_type   = "gp3"
  security_group = "staging-sg"
  ports = {
    "http"  = 80,
    "https" = 443,
    "ssh"   = 22,
    "mysql" = 3306,
    "ftp"   = 23,
    "dns"   = 53
  }
  instance_type  = "t2.micro"
  instance_names = ["ec2-1", "ec2-2"]
  vpc = "staging-vpc"
  subnet = "staging-subnet"
  route_table = "staging-route-table"
  igw = "staging-igw"
}
