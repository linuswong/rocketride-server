# 2. Start with permission-aware naive RAG

**Context:** The MVP needs cited answers over a small document corpus with source permissions.

**Decision:** Use compatible embeddings, cosine similarity, deterministic authorization and authorized content retrieval before the model.

**Alternatives:** GraphRAG, agentic retrieval, hybrid search and reranking in the initial release.

**Rationale:** A simpler retrieval path makes the access boundary and acceptance tests easier to establish.

**Consequences:** Handle authorized-result crowding and source freshness; improve retrieval only after the baseline passes.

**Verification status:** Product direction approved; synthetic backend filtering is mock-tested, not deployed end to end.
