# Agent 365 observability with a Foundry tutor

Use **Microsoft Agent 365 (A365) as the observability and governance hub** for a
Foundry agent, its identity, and its gateway-managed tools. The Algebra 2 tutor is
the demonstration workload: GPT-5.6 Luna, five curriculum lessons in Azure AI
Search, and a static course-information API.

The demo story is **observe activity, inspect dependencies, apply a control, and
observe the changed behavior**. Agent 365 brings the administrative view together;
Foundry runs the agent, AI Gateway enforces tool policy, and Application Insights
supports deeper runtime investigation.

## How the pieces fit together

| Component | Role in the observability demo |
| --- | --- |
| **Agent 365** | Central agent inventory, identity and ownership context, available activity analytics, and agent/tool governance. |
| **Foundry prompt agent** | Runs the tutor and supplies supported agent activity to Agent 365 after tenant enablement. |
| **AI Gateway** | Routes model requests and exposes `getCourseInfo`; Agent 365 discovers the MCP server and governs its tools through the gateway. |
| **Azure AI Search** | Supplies cited curriculum evidence through `knowledge_base_retrieve`, connected directly to the agent. |
| **Application Insights / Log Analytics** | Provides the project's connected diagnostics backend for detailed trace and failure investigation alongside Agent 365. |

Agent 365 activity collection and the project's Application Insights connection
are separate integrations. An Application Insights connection does not activate
Agent 365, and this sample does not claim that every raw model or tool trace
appears in its dashboards. The Search MCP connection bypasses AI Gateway, so it
is not governed by the gateway tool controls demonstrated here.

## Before the observability demo

Use the same Entra tenant for Azure and Agent 365. The tenant needs an Agent 365
license, administrator activation, and accepted terms before Foundry activity data
can flow. Follow [Agent 365 enablement](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-365-integration#enablement-and-data-collection).
Foundry prompt-agent activity collection is supported without adding a custom
telemetry SDK to this sample; resource-level collection must remain enabled.

Gateway inventory and tool controls require separate one-time administrator
consent under **Agents > Settings > Gateways**. Complete the setup below, then use
the [observe-and-govern walkthrough](#4-observe-and-govern-in-agent-365) to connect
the runtime activity with the administrative controls.

## 1. Deploy infrastructure

Install [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli),
[Azure Developer CLI](https://learn.microsoft.com/azure/developer/azure-developer-cli/install-azd),
Python 3.10+, and Node.js 22+ for the static-data Function. No Python packages are required.
Use an Azure subscription with resource creation and role-assignment permissions
(such as Owner) and GPT-5.6 Luna quota in North Central US.
The deploying identity also needs Microsoft Graph permissions to create and manage
an Entra app registration and service principal; Azure Owner alone isn't sufficient.
See [Microsoft Graph Bicep permissions](https://learn.microsoft.com/graph/templates/bicep/reference/applications?view=graph-bicep-1.0#permissions).
These commands create billable resources.

Run in **PowerShell from the repository root**:

```powershell
az login
az account set --subscription "<subscription-id>"
azd auth login

azd env new algebra2-dev --subscription (az account show --query id -o tsv) --location northcentralus
azd env set AZURE_PRINCIPAL_ID (az ad signed-in-user show --query id -o tsv)
azd up
```

Sign in to the same tenant in both CLIs. Provisioning creates Foundry, its project,
the model deployment, Search, workspace-based Application Insights with 30-day
Log Analytics retention, the project's Search and Application Insights connections,
and access roles. The project identity receives Log Analytics Reader on Application
Insights. The Application Insights resource ID and connection string are exported
as `APPLICATIONINSIGHTS_RESOURCE_ID` and `APPLICATIONINSIGHTS_CONNECTION_STRING`.
Provisioning also creates a standalone [Azure AI Gateway](https://ai.gateway.azure.com/docs)
with a system-assigned identity, a Foundry model provider, and an `algebra2-tutor`
alias for the existing model deployment. The gateway uses managed identity to
access Foundry; the developer and project identities receive AI Gateway Models User
scoped to the tutor alias.
No gateway API keys are created or exported.
It also creates a keyless project model connection to the gateway's Responses API.
`AZURE_AI_AGENT_MODEL` exports the connected reference
`<gateway>-model-gateway/algebra2-tutor`; the project managed identity authenticates
to the gateway, and the gateway identity authenticates to Foundry.

The gateway uses the existing deployment region (North Central US in the example
above), the Standard SKU, and creates an additional billable resource.
For an existing environment, rerun `azd up` to provision infrastructure and deploy
the static-data Function package. The Function uses Linux Flex Consumption (FC1),
Node.js 22, and no always-ready instances, so it scales to zero. Flex Consumption
uses a separate quota from legacy Consumption (Y1). Its managed identity accesses
host and deployment storage through the storage public endpoint; anonymous blob
and shared-key storage access are disabled.
To host only the Function
and its storage in another supported region, set
`azd env set AZURE_FUNCTION_LOCATION eastus2` before deployment.
For code-only changes, run `azd deploy course-info`.

If the project already has an Application Insights connection, set
`azd env set AZURE_APPLICATIONINSIGHTS_CONNECTION_NAME "<existing-connection-name>"`
before provisioning to reuse it and point it at the Bicep-managed component.

The gateway resource ID, assigned runtime endpoint, and model alias are exported
as `AZURE_AI_GATEWAY_RESOURCE_ID`, `AZURE_AI_GATEWAY_ENDPOINT`, and
`AZURE_AI_GATEWAY_MODEL`. Clients can use the endpoint plus
`default/models/openai/v1/chat/completions` or
`default/models/openai/v1/responses`, with the exported alias as
`model`. Signed-in users request the Microsoft Entra delegated scope
`https://ai.gateway.azure.com/Data.All`; managed identities and app-only clients
request `https://ai.gateway.azure.com/.default`.
See [gateway authentication](https://ai.gateway.azure.com/docs/security/authenticate-entra).
New versions of the prompt tutor use this gateway connection. For an existing
tutor, rerun `create_agent.py` after provisioning; provisioning alone does not
change an agent version. The separate hosted helper still uses its direct Foundry
model connection. This is model routing, not a blanket prohibition on direct
Foundry access.

## 2. Load the knowledge base and create the agent

```powershell
python .\scripts\load_data.py
python .\scripts\create_agent.py
```

The first script uploads the five lessons and creates the knowledge base.
The second calls the Foundry Agent Service REST API to create a versioned
`algebra2-tutor` prompt agent: GPT-5.6 Luna through the AI Gateway alias, tutor
instructions, and the `knowledge_base_retrieve` MCP tool. It saves the version
locally and adds the gateway's `getCourseInfo` MCP tool through a second
managed-identity project connection. Curriculum retrieval still connects directly
to Azure AI Search; model access and static course metadata requests use the gateway.
The instructions keep static demo metadata separate from curriculum evidence.
If you get a 403 immediately after provisioning, allow a few minutes for access
roles to propagate, then rerun the failed script.

## 3. Generate activity and confirm grounding

Invoke the tutor to generate activity for the Agent 365 walkthrough. A grounded
answer and successful tool calls establish the baseline before changing policy.

### Check curriculum grounding

```powershell
python .\scripts\smoke_test.py
```

The live check verifies curriculum retrieval, expected answers, source citations,
and refusal to invent an unsupported exam code. Success ends with:

```text
All groundedness smoke checks passed.
```

This is a focused smoke check, not a guarantee that every answer is grounded.

To try it yourself in the [Foundry Playground](https://ai.azure.com), open
`algebra2-tutor` and ask:

> What is the factoring workshop checkpoint name, and how do I solve
> x^2 - 5x + 6 = 0? Explain each step and cite the source lesson.

Expect **Cobalt Lantern**, roots **2 and 3**, and a citation to
`[02-quadratics.md]`.

### Prompts to demonstrate both tools

Use the latest `algebra2-tutor` version in the playground. These prompts do not
name the tools; inspect the run's tool calls to confirm which sources were used.

| Demo | Prompt | Expected tool and result |
| --- | --- | --- |
| Course metadata | What is my course code and level? What prerequisites and learning objectives does it have? | `course_info/getCourseInfo`: `ALG2-DEMO`, High school, Algebra 1, and demo learning objectives. |
| Curriculum retrieval | What is the factoring workshop checkpoint, and how do I solve x^2 - 5x + 6 = 0? Cite the lesson. | `curriculum/knowledge_base_retrieve`: Cobalt Lantern, roots 2 and 3, and `[02-quadratics.md]`. |
| Both tools | What course am I taking, and what topics does it cover? Find the factoring workshop checkpoint, then help me solve x^2 - 5x + 6 = 0, citing the lesson. | Both tools: static demo course metadata kept separate from cited curriculum evidence. |

Include the equation rather than asking for an unspecified "checkpoint problem."
The course endpoint returns static demonstration data, not curriculum evidence.

## 4. Observe and govern in Agent 365

With Agent 365 enabled in the same tenant, the Foundry prompt agent automatically
appears under **Agents > All agents > Registry** in the
[Microsoft 365 admin center](https://admin.microsoft.com/). No separate agent
registration script is needed.

### Observe the baseline

1. In a fresh Foundry Playground conversation, run the **Both tools** prompt above.
   Note the agent version and invocation time. Inspect the run to confirm both
   MCP calls and distinguish static metadata from curriculum evidence.
2. In **Agents > All agents > Registry**, open `algebra2-tutor`. Review its identity,
   ownership, and the activity and analytics available in your tenant. Allow for
   ingestion delay; registry visibility alone does not prove activity collection.
3. In **Agents > Tools**, open **Algebra 2 course information** to inspect the
   gateway MCP server and its `getCourseInfo` tool.
4. For individual-call details or failures, use Foundry tracing and the connected
   Application Insights resource. Use the invocation time and available run or
   correlation IDs to investigate; do not assume one shared identifier or every
   trace field is exposed across all surfaces.

Then run the tool-block and agent-block demos below, comparing each new invocation
with this baseline. Check the actual tool result and runtime outcome as well as
the admin setting: a tool denial is different from an unavailable agent.

If activity is missing, verify tenant licensing and accepted terms, generate a
new invocation, and check that Foundry's resource-level Agent 365 data collection
has not been disabled. See [data-collection settings](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-agent-365-data-collection)
and [supported integration capabilities](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-365-integration).

Registry visibility does not publish the tutor as a Teams or Microsoft 365 Copilot app.

### Govern MCP tools through AI Gateway

With one-time tenant-admin consent under **Agents > Settings > Gateways**, Agent 365
discovers MCP servers registered in AI Gateway and lists them under **Agents > Tools**.
Administrators can block or unblock entire servers or individual tools (tool-level
control requires a static allowed-tool list). Agent 365 sets governance policy;
AI Gateway enforces it at runtime and provides signals for auditing.
See [Agent 365 and AI Gateway](https://learn.microsoft.com/azure/ai-gateway/agent-365).

Provisioning publishes a `course-info` MCP server with one statically allowed tool,
`getCourseInfo`. AI Gateway converts the Function's OpenAPI operation into an MCP
tool and uses its managed identity to call the Entra-protected API. Easy Auth
requires a token for the Function API and permits only the gateway identity.
The HTTP trigger's `anonymous` binding avoids a second Function-key requirement;
it does not bypass Easy Auth. No API client secret or Function key is needed.

The tool returns static sample course metadata: course name and code, level, topics,
prerequisites, and learning objectives, not curriculum retrieval results.
The developer and Foundry project identities receive AI Gateway Tools User scoped
to this MCP server. Use `AZURE_AI_GATEWAY_MCP_ENDPOINT` to connect an MCP client;
the same gateway token scopes described above apply. The Function URL and Entra
application client ID are exported as `AZURE_STATIC_DATA_FUNCTION_ENDPOINT` and
`AZURE_STATIC_DATA_API_CLIENT_ID`. Direct calls to the Function without the gateway
identity are rejected.

Agent 365 consent remains a tenant-admin action. Rerun `create_agent.py` to publish
a new tutor version connected to `getCourseInfo`; existing agent versions are not
modified. The tutor's existing curriculum MCP connection remains unchanged.

### Demo: disable and restore a tool

With gateway consent already enabled, use an administrator account in the
[Microsoft 365 admin center](https://admin.microsoft.com/):

1. Open **Agents > Tools** and search for **Algebra 2 course information**
   (the display name, not the resource name `course-info`).
2. Select that MCP server, open its **Tools** tab, and disable `getCourseInfo`.
3. Start a fresh playground conversation and repeat the course-metadata prompt.
   The gateway should deny the tool call; inspect the tool result rather than
   expecting an HTTP failure. Tool-level blocks return JSON-RPC `isError: true`
   inside HTTP 200. The agent should report the limitation, not invent metadata.
4. Re-enable `getCourseInfo` in the same tab, then repeat in a fresh conversation
   to confirm that metadata is available again.

This blocks the tool for callers using this gateway, not the whole agent.
Curriculum retrieval remains available because its MCP connection goes directly
to Azure AI Search. To block the entire gateway MCP server instead, select
**Block** on its details page; reverse with **Unblock**.
See [AI Gateway tool governance](https://learn.microsoft.com/azure/ai-gateway/agent-365#control-access-to-individual-tools).

### Demo: disable and restore the agent

Use an **AI Administrator** or **Global Administrator** account; activate its role
first if your tenant uses Privileged Identity Management.

1. Open **Agents > All agents > Registry** and select `algebra2-tutor`.
2. Select **Block** below the agent's name. In the confirmation pane, select
   **Block agent** and **Save**.
3. Allow up to 10 minutes for the Foundry runtime state to update, then start a
   fresh playground invocation. For agents subject to Foundry's Entra-state
   enforcement, the agent should be unavailable, not merely unable to use a tool.
4. Select **Unblock**, confirm **Unblock agent**, and **Save**. After propagation,
   repeat a demo prompt. The agent must also remain enabled in Foundry.

Blocking preserves the agent definition and Azure resources; it does not
separately block the shared MCP server. Foundry agents created before
**October 23, 2026 at 16:00 UTC** have a legacy enforcement exception: an Agent 365
block alone does not stop their runtime. Coordinate with the owner to disable
those agents in Foundry instead.
See [Agent 365 block/unblock steps](https://learn.microsoft.com/microsoft-agent-365/admin/agent-actions#block-or-unblock-agents)
and [Foundry runtime enforcement](https://learn.microsoft.com/azure/foundry/control-plane/govern-agent-infrastructure-entra-admin).

## Optional: minimal hosted agent

The `hosted-agent` directory contains `algebra2-helper`, a small Python hosted
agent using the same Foundry project and model. Unlike `algebra2-tutor`, it
has no curriculum retrieval or tools. See `hosted-agent\README.md` for local
run and deployment instructions.

Its registry entry alone is not proof of Agent 365 telemetry export. Hosted agents
have additional SDK, hosting-library, and permissions requirements; this
walkthrough's observability baseline is the `algebra2-tutor` prompt agent.

## Clean up

When finished, `azd down --purge` deletes the deployed Azure resources. Entra
registrations are tenant-scoped: record `AZURE_STATIC_DATA_API_CLIENT_ID` first,
then delete that app registration separately with
`az ad app delete --id "<client-id>"`.
