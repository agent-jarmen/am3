# Hosted Tenant Isolation Postmortem

Date: 2026-04-27

## Summary

Hosted/public MCP tenant isolation was at risk because several code paths used
workspace- or project-shaped values where the security boundary needed to be an
authenticated account id. The bug class was not one single bad query. It was a
category error: `account_id`, `workspace_id`, and `project_id` were being allowed
to overlap in routing, filtering, auth readiness, and Neo4j schema decisions.

The corrected model is:

- `account_id` separates customer accounts and is the tenant/security boundary.
- `workspace_id` is an application/session concept inside an account.
- `project_id` is an optional in-account memory/project filter.
- Public MCP must fail closed unless auth resolves exactly one `account_id`.

## Impact

The concrete risk was cross-account data leakage or write collision in hosted
public/shared Neo4j. A normal reviewer/demo account and a personal/operator
account could have been routed or scoped incorrectly if the process default
graph, static public keys, or project/workspace fields were misconfigured.

The highest-risk defect was the old Neo4j uniqueness constraint:

```cypher
FOR (m:Memory) REQUIRE (m.source_key, m.content_hash) IS UNIQUE
```

Even after hosted writes changed to MERGE on
`(account_id, source_key, content_hash)`, that old global constraint would still
prevent two accounts from independently ingesting the same content.

## Root Causes

1. The deployment plan initially treated `project_id` / `workspace_id` as if
   either could stand in for tenant identity.
2. Public MCP middleware validated auth but originally did not bind a complete
   tenant-aware auth context into FastMCP tool execution.
3. Static public MCP keys authenticated the caller but did not require a
   separate account mapping.
4. OpenClaw private graph routing used `AM_OPERATOR_WORKSPACE_IDS`, while the
   public MCP hardening moved to `AM_OPERATOR_ACCOUNT_IDS`.
5. Neo4j schema bootstrap still installed the old global Memory uniqueness
   constraint.
6. Compose/Sprite deployment wiring lagged behind the new env var contract.

## Fixes Applied

- Added public MCP tenant helper in `src/am_server/public_mcp_tenant.py`.
- Added `account_id` to auth context and public MCP context propagation.
- Required `AM_SERVER_PUBLIC_MCP_KEY_ACCOUNT_IDS` for static public MCP keys.
- Migrated operator/private graph routing to `AM_OPERATOR_ACCOUNT_IDS`.
- Changed Memory schema bootstrap to drop `memory_unique` and create
  `memory_account_unique` on `(account_id, source_key, content_hash)`.
- Preserved `project_id` as optional in-account scope only.
- Added account filtering to public research/conversation/unified search paths.
- Updated Compose, systemd, and Sprite env templates for account-aware routing.
- Rejected old OAuth bootstrap format in readiness logic.

## Regression Coverage

The following tests should be treated as the minimum guardrail set for this bug
class:

- `tests/test_public_mcp_tenant.py`
  - public MCP does not default `project_id` to account id
  - public MCP passes `account_id` separately from `project_id`
  - public code tools require account-bound repo visibility
  - discovery lists only account-visible projects/repos
  - operator/private graph routing uses account allowlist
- `tests/test_connection.py`
  - schema bootstrap drops old global `memory_unique`
  - schema bootstrap creates `memory_account_unique`
- `tests/test_am_server.py`
  - public MCP rejects static keys without account mapping
  - public MCP rejects accountless operator/REST fallback
  - old OAuth bootstrap format does not make readiness green
- `tests/test_neo4j_routing.py`
  - operator graph routing is account-based, not workspace-based
- `tests/test_deployment_contracts.py`
  - deployment env templates and Compose expose account-aware routing vars
  - docs/templates no longer advertise `AM_OPERATOR_WORKSPACE_IDS`

## Future Rules

- Never use `project_id` to separate accounts.
- Never use `workspace_id` to decide hosted physical graph routing.
- Never let public MCP continue with an auth context missing `account_id`.
- Never add account-aware MERGE keys without also checking Neo4j constraints.
- Every new hosted/public read path must accept and enforce `account_id`.
- Every deployment surface must expose the same tenant env contract before
  claiming readiness.

