terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

# The dev environment plans one instance at the size the advisor recommends.
# Nothing is applied from CI: the workflow only runs fmt, validate and the
# mocked tests.
module "shape_resize" {
  source = "../../modules/shape_resize"

  compartment_id      = var.compartment_id
  availability_domain = var.availability_domain
  display_name        = var.display_name
  shape               = var.shape
  ocpus               = var.ocpus
  memory_in_gbs       = var.memory_in_gbs
  image_id            = var.image_id
  subnet_id           = var.subnet_id
  assign_public_ip    = var.assign_public_ip

  freeform_tags = {
    managed_by = "shapefit"
  }
}
