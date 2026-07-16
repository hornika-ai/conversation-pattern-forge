# Promotion contract

Promotion is a controlled preview chain:

```text
reviewed object → PromotionPlan → RoutePacket → TargetProjection → preview
```

Every projected object retains source object IDs and versions, evidence lineage, review decisions, policy version, destination, conditions, and reprise pointers. The MVP cannot write to any destination.

Conceptual routes:

- scan, frozen slice, and run → `04_Traces`;
- assessment and review decisions → `08_System/Governance`;
- approved workflow → `05_Wiki`;
- approved skill → `07_AgentOps` after later review;
- project context → matching project capsule;
- circulation and reprise → WorkspaceIA.

Installation, copying, publishing, or automatic promotion is outside the MVP.
