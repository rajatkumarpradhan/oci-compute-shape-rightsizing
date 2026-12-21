# The provider is mocked, so these tests plan the instance and assert on the
# planned values without credentials or a real tenancy.
mock_provider "oci" {}

variables {
  tenancy_ocid        = "ocid1.tenancy.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  region              = "ap-mumbai-1"
  compartment_id      = "ocid1.compartment.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  availability_domain = "kIdk:AP-MUMBAI-1-AD-1"
  image_id            = "ocid1.image.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  subnet_id           = "ocid1.subnet.oc1.ap-mumbai-1.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}

run "plans_the_recommended_size" {
  command = plan

  assert {
    condition     = module.shape_resize.ocpus == 3
    error_message = "the planned instance should carry the recommended OCPU count."
  }

  assert {
    condition     = module.shape_resize.memory_in_gbs == 43
    error_message = "the planned instance should carry the recommended memory."
  }

  assert {
    condition     = module.shape_resize.shape == "VM.Standard.E5.Flex"
    error_message = "the planned instance should stay on a flexible shape."
  }

  assert {
    condition     = module.shape_resize.estimated_monthly > 0
    error_message = "the module should price the planned size."
  }
}

run "prices_the_size" {
  command = plan

  assert {
    condition     = module.shape_resize.estimated_monthly == 126.53
    error_message = "3 OCPU and 43 GB at the sample rates should price at 126.53/month."
  }
}

run "accepts_a_fractional_resize" {
  command = plan

  variables {
    ocpus         = 1.5
    memory_in_gbs = 8
  }

  assert {
    condition     = module.shape_resize.ocpus == 1.5
    error_message = "a fractional OCPU count should be accepted on a flexible shape."
  }
}

run "rejects_a_fixed_shape" {
  command = plan

  variables {
    shape = "VM.Standard2.4"
  }

  expect_failures = [var.shape]
}

run "rejects_zero_ocpus" {
  command = plan

  variables {
    ocpus = 0
  }

  expect_failures = [var.ocpus]
}

run "rejects_memory_below_one_gb_per_ocpu" {
  command = plan

  variables {
    ocpus         = 8
    memory_in_gbs = 4
  }

  expect_failures = [var.memory_in_gbs]
}
