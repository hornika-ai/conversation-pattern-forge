"""Pseudonym boundary declaration.

Real identity mappings must remain outside the repository. The implementation
must never export the private mapping with a public slice.
"""

PRIVATE_MAPPING_MUST_STAY_EXTERNAL = True
PUBLIC_IDS_MUST_BE_PSEUDONYMOUS = True
