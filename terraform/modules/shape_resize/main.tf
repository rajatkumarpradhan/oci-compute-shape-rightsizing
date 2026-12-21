terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

# One instance at a chosen flexible size. Applying a smaller size here is the
# change the advisor recommends; the module does not touch anything else on
# the instance.
resource "oci_core_instance" "this" {
  availability_domain = var.availability_domain
  compartment_id      = var.compartment_id
  display_name        = var.display_name
  shape               = var.shape

  shape_config {
    ocpus         = var.ocpus
    memory_in_gbs = var.memory_in_gbs
  }

  source_details {
    source_type = "image"
    source_id   = var.image_id
  }

  create_vnic_details {
    subnet_id        = var.subnet_id
    assign_public_ip = var.assign_public_ip
  }

  freeform_tags = var.freeform_tags

  lifecycle {
    # The boot volume is replaced outside this module, so its image is not
    # tracked here.
    ignore_changes = [source_details[0].source_id]
  }
}
