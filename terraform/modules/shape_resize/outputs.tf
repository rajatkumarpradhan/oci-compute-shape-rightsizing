output "instance_id" {
  description = "OCID of the instance."
  value       = oci_core_instance.this.id
}

output "shape" {
  description = "Shape the instance is planned with."
  value       = oci_core_instance.this.shape
}

output "ocpus" {
  description = "OCPUs on the planned instance."
  value       = oci_core_instance.this.shape_config[0].ocpus
}

output "memory_in_gbs" {
  description = "Memory on the planned instance."
  value       = oci_core_instance.this.shape_config[0].memory_in_gbs
}

output "estimated_monthly" {
  description = "Monthly list price for this size at the configured rates."
  value = floor(
    (var.ocpus * var.price_per_ocpu_hour + var.memory_in_gbs * var.price_per_gb_hour)
    * var.billing_hours * 100 + 0.5
  ) / 100
}
