variable "compartment_id" {
  description = "Compartment that owns the instance."
  type        = string
}

variable "availability_domain" {
  description = "Availability domain for the instance."
  type        = string
}

variable "display_name" {
  description = "Instance display name."
  type        = string
}

variable "shape" {
  description = "Flexible compute shape. A fixed shape cannot be resized in place, so only .Flex shapes are accepted."
  type        = string

  validation {
    condition     = can(regex("\\.Flex$", var.shape))
    error_message = "shape must be a flexible shape such as VM.Standard.E5.Flex."
  }
}

variable "ocpus" {
  description = "OCPUs for the instance. Fractional sizes are allowed on flexible shapes."
  type        = number

  validation {
    condition     = var.ocpus >= 1 && var.ocpus <= 64
    error_message = "ocpus must be between 1 and 64."
  }
}

variable "memory_in_gbs" {
  description = "Memory in GB. OCI needs at least 1 GB per OCPU on a flexible shape."
  type        = number

  validation {
    condition     = var.memory_in_gbs >= var.ocpus && var.memory_in_gbs <= 1024
    error_message = "memory_in_gbs must be at least one GB per OCPU and at most 1024."
  }
}

variable "image_id" {
  description = "Boot image OCID."
  type        = string
}

variable "subnet_id" {
  description = "Subnet for the primary VNIC."
  type        = string
}

variable "assign_public_ip" {
  description = "Whether the primary VNIC gets a public address."
  type        = bool
  default     = false
}

variable "freeform_tags" {
  description = "Freeform tags applied to the instance."
  type        = map(string)
  default     = {}
}

variable "price_per_ocpu_hour" {
  description = "Hourly price per OCPU used for the estimate. The default is the illustrative rate from samples/catalog.json, not a quoted OCI price."
  type        = number
  default     = 0.0304

  validation {
    condition     = var.price_per_ocpu_hour >= 0
    error_message = "price_per_ocpu_hour must not be negative."
  }
}

variable "price_per_gb_hour" {
  description = "Hourly price per GB of memory used for the estimate. The default is the illustrative rate from samples/catalog.json, not a quoted OCI price."
  type        = number
  default     = 0.00191

  validation {
    condition     = var.price_per_gb_hour >= 0
    error_message = "price_per_gb_hour must not be negative."
  }
}

variable "billing_hours" {
  description = "Hours in the billing month used for the estimate."
  type        = number
  default     = 730

  validation {
    condition     = var.billing_hours > 0
    error_message = "billing_hours must be greater than zero."
  }
}
