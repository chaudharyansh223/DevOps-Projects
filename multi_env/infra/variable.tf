variable "environment" {
  description = "this a env name"
  type        = string
}
variable "key_pair" {
  description = "this is a key_pair name"
  type        = string
}
variable "ebs_vol_size" {
  description = "this is a volumen size"
  type        = number
}
variable "ebs_vol_type" {
  description = "this is a vol type"
  type        = string
}
variable "security_group" {
  description = "this is security group name"
  type        = string
}
variable "ports" {
  description = "these are all ports"
  type        = map(number)
}
variable "instance_type" {
  description = "type of instance"
  type        = string
}
variable "instance_names" {
  description = "no. of instance you waana create"
  type        = list(string)

}
variable "vpc" {
  description = "this is vpc name"
  type = string
}
variable "subnet" {
  description = "this is a subnet name"
  type = string
}
variable "igw" {
  description = "this is a igw name"
  type = string
}
variable "route_table" {
  description = "this is a routing table name"
  type = string
}
