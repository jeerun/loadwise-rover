# Shared assets

The included portable host baseline needs no external CAD or video assets.

Store source code, text parameters, small simulation assets, documentation and compact evidence in Git. For large original CAD or video files, choose a team-approved Drive folder or other suitable storage only when needed. Do not place the active Git working tree inside a cloud-sync folder.

For each external asset record:

| Field | Required content |
|---|---|
| Asset ID / purpose | Stable ID and why the project uses it |
| Version / checksum | Immutable version and SHA-256 |
| Owner / rights | Actual author and permitted use |
| Location / access | Real team-accessible URL and access procedure |
| Local destination | Expected relative path, usually under assets/local/ |
| Required for | Exact experiment/demo, or explicitly optional |
| Validation | Units, scale, mass/inertia provenance, applicable checks |

No external assets are registered yet. Keep API tokens, credentials, activation files and proprietary QNX distributions outside both the Git deliverable and any general team-sharing folder.

Official reference: [GitHub large-file guidance](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github). Check current limits and quota implications before selecting Git LFS.
