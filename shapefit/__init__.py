"""shapefit - compute shape rightsizing from OCI Monitoring samples.

The package reads a metrics snapshot and a shape catalog, then decides per
instance whether a smaller flexible shape still carries the measured load.
Nothing here talks to the OCI API: the inputs are the JSON files that
`samples/` describes, so the same logic runs offline and in CI.
"""

__version__ = "1.0.0"
