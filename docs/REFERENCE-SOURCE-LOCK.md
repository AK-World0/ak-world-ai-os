# Reference Source Lock

The following directories are reference masters and must remain read-only:

- `references/dreams-ai-static/`
- `references/tailadmin-static/`

The source ZIP hashes are recorded in `references/SOURCE-ZIP-SHA256.txt`.

Production code must not be developed by editing these static files. Selected visual and interaction patterns should be rebuilt as typed reusable components in `apps/web` and `packages/ui`.
