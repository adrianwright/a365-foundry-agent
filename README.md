# Algebra 2 tutor with Microsoft Foundry IQ

An infrastructure-first sample: a Microsoft Foundry project and model, Azure AI
Search (the Foundry IQ retrieval layer), five Markdown lessons, and a versioned
agent connected to a knowledge base over MCP.

**No resources have been deployed.** Offline validation and dry runs do not
authenticate to Azure or make Azure API calls. There are no automatic deployment
or post-provision hooks.

## Repository layout

All commands below use the checkout location
`/home/runner/work/a365-foundry-agent/a365-foundry-agent`; replace that prefix if
you move the checkout.

- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/azure.yaml`: azd infrastructure entry point.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/infra/`: subscription-scoped Bicep; resource group, Foundry account/project, model deployment, Basic Search service with semantic ranking, identities, and scoped RBAC.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/curriculum/`: five lessons covering functions, quadratics, polynomials, exponentials/logarithms, and sequences.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/load_data.py`: creates a semantic index, uploads lessons, and creates the Foundry IQ knowledge source and knowledge base.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/create_agent.py`: creates a managed-identity MCP project connection and a prompt-agent version.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/smoke_test.py`: tests retrieval-backed answers and abstention.
- `/home/runner/work/a365-foundry-agent/a365-foundry-agent/tests/test_sample.py`: offline unit tests, including negative groundedness cases.

## Validate locally (no Azure deployment)

Prerequisites: Python 3.10+ and the [Bicep CLI](https://learn.microsoft.com/azure/azure-resource-manager/bicep/install).
Python scripts use only the standard library; no pip installation is needed.

```bash
bicep build /home/runner/work/a365-foundry-agent/a365-foundry-agent/infra/main.bicep --outfile /tmp/algebra2-main.json
python -m unittest discover -s /home/runner/work/a365-foundry-agent/a365-foundry-agent/tests -v
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/load_data.py --dry-run
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/create_agent.py --dry-run
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/smoke_test.py --dry-run
```

Dry runs print planned request bodies and use placeholder endpoints unless
environment variables are supplied. The smoke dry run prints the three planned
requests; **it does not claim that a live agent is grounded**. Unit tests use
mocked responses. Bicep compilation validates syntax and resource schemas, not
subscription quotas, regional availability, permissions, or live API behavior.

## Architecture and authentication

1. Bicep provisions Foundry, a project, a `gpt-5.6-luna` GlobalStandard deployment,
   and Azure AI Search. Both services disable key authentication. A keyless
   `CognitiveSearch` project connection registers Search for discovery under
   **Knowledge** in Foundry; this is separate from the agent's MCP connection.
2. The loader uploads each small lesson as one document with a stable ID and
   filename. Its Search index knowledge source exposes the title, content, and
   filename for evidence and citations. Search indexes and Foundry IQ knowledge
   objects are data-plane resources, so they are created by the script, not ARM.
3. The knowledge base uses `minimal` reasoning and `extractiveData`: semantic
   text retrieval without embeddings or a separate retrieval-planning model.
4. The agent accesses only `knowledge_base_retrieve` at the knowledge base's
   MCP endpoint. A `RemoteTool` connection uses the **project's managed identity**,
   granted Search Index Data Reader. The project can also invoke its account's
   model via Cognitive Services OpenAI User.
5. Local scripts acquire short-lived bearer tokens through Azure CLI. The caller
   receives Search Service Contributor, Search Index Data Contributor, and Azure
   AI User. Tokens are never written to state files or printed in request plans.

The sample targets **Azure public cloud**. Public endpoints are enabled to allow
local scripts and the managed agent to connect; Entra ID/RBAC is still required.
It is a teaching sample, not a private-network production architecture.
Automatic MCP approval is limited to this read-only retrieval tool.

API contracts are pinned: Search `2025-11-01-preview`, Foundry agents `v1`,
project Responses `/openai/v1/responses`, and ARM project connections
`2025-10-01-preview`. Preview APIs can change.

## Optional future Azure execution (not part of local validation)

The following commands **create billable resources or call Azure**. Do not run
them when only validating this repository. They are provided for a future,
explicitly authorized deployment.

Prerequisites: [Azure Developer CLI](https://learn.microsoft.com/azure/developer/azure-developer-cli/install-azd),
Azure CLI, an Azure subscription with `Microsoft.CognitiveServices` and
`Microsoft.Search` registered, and a region supporting Foundry Agent Service,
Search semantic ranking/Foundry IQ, and the selected model/version with sufficient
GlobalStandard quota. The deployer needs resource creation and role-assignment
permissions (for example Contributor plus User Access Administrator).
The caller creating the ARM project connection also needs Contributor at the
project or a parent scope.

From the repository directory:

```bash
cd /home/runner/work/a365-foundry-agent/a365-foundry-agent
az login
azd auth login
azd env new algebra2-dev
azd env set AZURE_SUBSCRIPTION_ID "<subscription-id>"
azd env set AZURE_LOCATION "<supported-region>"
azd env set AZURE_PRINCIPAL_ID "$(az ad signed-in-user show --query id -o tsv)"
# PROVISIONS BILLABLE RESOURCES; do not run for offline validation:
azd provision
# Wait for RBAC propagation, then explicitly load data and create the agent:
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/load_data.py
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/create_agent.py
# After documents become searchable, calls the live agent (incurs usage):
python /home/runner/work/a365-foundry-agent/a365-foundry-agent/scripts/smoke_test.py
```

Use the same tenant/subscription in both CLIs. For service-principal execution,
set the principal's **object ID** and change the `principalType` Bicep parameter
to `ServicePrincipal`. Model name, version, and capacity are Bicep parameters;
adjust them before provisioning if the defaults are unavailable.

Scripts read `azd env get-values --output json` from the current environment.
Process environment variables override those values. Without azd, export every
output named in
`/home/runner/work/a365-foundry-agent/a365-foundry-agent/infra/main.bicep`
except `AZURE_RESOURCE_GROUP` (which the scripts do not use).
Run from the repository root when relying on azd environment discovery.

The loader can be rerun: resources are updated and existing document IDs are
merged/uploaded. It fails on individual document upload errors. It does not prune
documents if files are renamed or removed; use a new index/base for a different
curriculum. Agent creation deliberately creates a new immutable version each
time and records its name, version, and project endpoint in the ignored
`/home/runner/work/a365-foundry-agent/a365-foundry-agent/.agent-state.json`.
The smoke test checks that state against the selected environment.

A 403 commonly indicates missing roles or RBAC propagation (allow several
minutes). Empty retrieval immediately after loading can indicate indexing delay.
Check model quota, region support, and pinned API availability for other failures.
The scripts do not silently retry creates or grant extra roles.

After an authorized deployment, delete billable resources with `azd down --purge`
from the repository directory, and remove the local agent state file.

## Groundedness smoke-test contract

Each case starts a fresh request to the saved agent version and forces tool use:

- Quadratics: retrieve the curriculum-only checkpoint **Cobalt Lantern**, roots
  2 and 3, and cite `[02-quadratics.md]`.
- Sequences: retrieve **Violet Harbor**, sixth term 20, and cite `[05-sequences.md]`.
- Unsupported question: retrieve first, then answer exactly
  `That information is not in the curriculum.` for an unknown exam unlock code.

A case fails unless the response completes, a successful curriculum
`knowledge_base_retrieve` call appears in the response trace, and the answer
contains the expected facts. Positive cases also require the citation and
retrieved tool evidence containing the source filename and expected facts.
Any failure exits nonzero. Distinct checkpoint phrases prevent ordinary model
knowledge of algebra from being sufficient to pass.

This is a deterministic integration **smoke check**, not a comprehensive semantic
groundedness evaluator: it does not prove that every generated claim is supported.
Live behavior, quota, and API compatibility remain unverified until an authorized
Azure run. A365 registration and observability are outside this sample's scope.

## References

- [Foundry IQ knowledge bases](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base)
- [Search-index knowledge sources](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-search-index)
- [Foundry IQ agent integration](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect)
- [Foundry Responses API](https://learn.microsoft.com/azure/foundry/agents/quickstarts/responses-api)
