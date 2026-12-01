# 6. Enforce authorization deterministically

**Context:** Retrieved text may contain restricted data, and a model can omit or manipulate tool calls.

**Decision:** A trusted component checks identity, freshness and FGA before restricted content enters model context; errors fail closed.

**Alternatives:** Ask the LLM to call an authorization tool or filter only the generated answer.

**Rationale:** Authorization must not depend on probabilistic agent behavior or post-generation redaction.

**Consequences:** Restrict direct access to model/store paths and recheck revocation, cached answers and conversation history.

**Verification status:** A synthetic backend callback test instruments model input; a mandatory native engine boundary is not established.
