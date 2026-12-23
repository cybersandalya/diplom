terraform {
  required_version = ">= 1.5.0"
}

variable "vm_name" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,39}$", var.vm_name))
    error_message = "Недопустимое имя ВМ."
  }
}

variable "os_image" {
  type = string
  validation {
    condition     = contains(["Ubuntu 24.04", "Debian 12"], var.os_image)
    error_message = "Неизвестный образ."
  }
}

variable "vcpu" {
  type = number
}

variable "ram_gib" {
  type = number
}

variable "disk_gib" {
  type = number
}

variable "hours" {
  type = number
  validation {
    condition     = var.hours >= 1 && var.hours <= 744 && floor(var.hours) == var.hours
    error_message = "Задайте целое число часов от 1 до 744."
  }
}

variable "hourly_kopecks" {
  type = number
}

output "offline_preview" {
  description = "Учебная конфигурация без создания облачных ресурсов."
  value = {
    name             = var.vm_name
    image            = var.os_image
    vcpu             = var.vcpu
    ram_gib          = var.ram_gib
    disk_gib         = var.disk_gib
    estimated_rubles = var.hours * var.hourly_kopecks / 100
  }
  precondition {
    condition     = var.vcpu == 2 && var.ram_gib == 4 && var.disk_gib == 20 && var.hourly_kopecks == 450
    error_message = "Ожидается учебный тариф demo-1."
  }
}
