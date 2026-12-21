variable "tenancy_ocid" {
  description = "Tenancy OCID. Only needed for a real plan or apply."
  type        = string
}

variable "region" {
  description = "Region identifier, for example ap-mumbai-1."
  type        = string
}

variable "compartment_id" {
  description = "Compartment for the instance."
  type        = string
}

variable "availability_domain" {
  description = "Availability domain name, for example kIdk:AP-MUMBAI-1-AD-1."
  type        = string
}

variable "image_id" {
  description = "Boot image OCID."
  type        = string
}

variable "subnet_id" {
  description = "Subnet for the primary VNIC."
  type        = string
}

variable "display_name" {
  description = "Instance display name."
  type        = string
  default     = "web-01"
}

variable "shape" {
  description = "Flexible shape for the instance."
  type        = string
  default     = "VM.Standard.E5.Flex"

  validation {
    condition     = can(regex("\\.Flex$", var.shape))
    error_message = "shape must be a flexible shape such as VM.Standard.E5.Flex."
  }
}

variable "ocpus" {
  description = "OCPUs for the instance."
  type        = number
  default     = 3

  validation {
    condition     = var.ocpus >= 1 && var.ocpus <= 64
    error_message = "ocpus must be between 1 and 64."
  }
}

variable "memory_in_gbs" {
  description = "Memory in GB, at least 1 GB per OCPU."
  type        = number
  default     = 43

  validation {
    condition     = var.memory_in_gbs >= var.ocpus && var.memory_in_gbs <= 1024
    error_message = "memory_in_gbs must be at least one GB per OCPU and at most 1024."
  }
}

variable "assign_public_ip" {
  description = "Whether the instance gets a public address."
  type        = bool
  default     = false
}
