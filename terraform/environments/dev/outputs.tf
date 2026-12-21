output "instance_id" {
  value = module.shape_resize.instance_id
}

output "shape" {
  value = module.shape_resize.shape
}

output "ocpus" {
  value = module.shape_resize.ocpus
}

output "memory_in_gbs" {
  value = module.shape_resize.memory_in_gbs
}

output "estimated_monthly" {
  value = module.shape_resize.estimated_monthly
}
