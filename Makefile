.PHONY: test report fmt tf-init tf-test check

test:
	python3 -m unittest discover -s tests -t . -v

report:
	python3 -m shapefit.cli samples/metrics.json --catalog samples/catalog.json

fmt:
	cd terraform/environments/dev && terraform fmt -check -recursive ../..

tf-init:
	cd terraform/environments/dev && terraform init -backend=false -input=false

tf-test: tf-init
	cd terraform/environments/dev && terraform test

check: test report tf-test
