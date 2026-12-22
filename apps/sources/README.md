# Sources

Opt-in named configurations, manual previews, and explicit bounded collection with
versioned observations and run status. Source identity is scoped by kind, endpoint
(or local directory), and live/fixture mode. Record IDs come from source-specific
identifiers or a source URL fallback; conflicting duplicate IDs within a batch fail
atomically. A failed run does not discard prior evidence. Partial samples are not
inventories of all active records. No automatic scheduling or external writes.
