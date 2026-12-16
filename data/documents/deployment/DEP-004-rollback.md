---
document_id: DEP-004
title: Rollback procedures
document_type: deployment
environment: [production]
version: 1.0.0
status: approved
related_documents: [DEP-002]
informed_by: []
---

# Rollback

IC-approved. Revert artifact then config. For secret rotation rollbacks, restore the previous **key_id** in the correct env slot before deleting the new key. Verify ready probes and one synthetic checkout.
