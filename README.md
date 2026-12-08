# See your agent in Agent 365

A small Algebra 2 tutor demonstrates **A365 observability and governance**.
Foundry runs the agent, AI Gateway connects its model and course-info tool, and
Agent 365 brings the administrative view together.

**Run it. Observe it. Block a tool. See what changes.**

## Get ready

You'll need Azure and Agent 365 in the same Entra tenant. For activity collection,
an administrator must enable Agent 365 with a valid license and accept its terms.
For tool controls, also enable gateway consent under
**Agents > Settings > Gateways** in the [Microsoft 365 admin center](https://admin.microsoft.com/).

Already deployed? Jump to [Try the tutor](#try-the-tutor).

<details>
<summary><strong>Deploy the sample</strong></summary>

Install [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli),
[azd](https://learn.microsoft.com/azure/developer/azure-developer-cli/install-azd),
Python 3.10+, and Node.js 22+. No Python packages are needed.

Your Azure identity needs resource creation and role-assignment permissions,
plus [Microsoft Graph permissions](https://learn.microsoft.com/graph/templates/bicep/reference/applications?view=graph-bicep-1.0#permissions)
to create an app registration and service principal. Azure Owner alone isn't
enough. The example uses GPT-5.6 Luna quota in North Central US.

Run in **PowerShell from the repository root**. This creates billable resources.

```powershell
az login
az account set --subscription "<subscription-id>"
azd auth login

azd env new algebra2-dev --subscription (az account show --query id -o tsv) --location northcentralus
azd env set AZURE_PRINCIPAL_ID (az ad signed-in-user show --query id -o tsv)
azd up

python .\scripts\load_data.py
python .\scripts\create_agent.py
python .\scripts\smoke_test.py
```

Sign both CLIs into the same tenant. The scripts load five lessons, create a
versioned tutor with both MCP tools, and check curriculum grounding.
The smoke check ends with `All groundedness smoke checks passed.`

For region overrides or an existing Application Insights connection, see
**Deployment options** below before running `azd up`.

</details>

## Try the tutor

Open the latest `algebra2-tutor` version in the [Foundry Playground](https://ai.azure.com)
and start a fresh conversation:

> What course am I taking, and what topics does it cover? Find the factoring
> workshop checkpoint, then help me solve x^2 - 5x + 6 = 0, citing the lesson.

**Look for two tool calls:** `getCourseInfo` returns static demo metadata;
`knowledge_base_retrieve` supplies curriculum evidence. Expect **Cobalt Lantern**,
roots **2 and 3**, and `[02-quadratics.md]`.

<details>
<summary>Prompts for each tool separately</summary>

**Course information**

> What is my course code and level? What prerequisites and learning objectives
> does it have?

Expect `ALG2-DEMO`, High school, Algebra 1, and demo learning objectives.

**Curriculum**

> What is the factoring workshop checkpoint, and how do I solve
> x^2 - 5x + 6 = 0? Cite the lesson.

Include the equation rather than asking for an unspecified "checkpoint problem."

</details>

## Observe in Agent 365

1. Note the invocation time and agent version in the playground.
2. In the [Microsoft 365 admin center](https://admin.microsoft.com/), open
   **Agents > All agents > Registry > algebra2-tutor**. Review its identity,
   ownership, and available activity analytics.
3. Open **Agents > Tools** and search for **Algebra 2 course information**.
   This is the gateway MCP server's display name, not `course-info`.
4. For individual-call details, use Foundry tracing and the connected
   **Application Insights** resource alongside A365's administrative view.

Allow for activity ingestion delay. Registry visibility alone doesn't prove
telemetry is flowing; see **Observability notes** below if activity is missing.

## Change behavior from A365

### Disable a tool

1. Open **Agents > Tools > Algebra 2 course information > Tools**.
2. Disable **getCourseInfo**.
3. In a **fresh playground conversation**, repeat the course-information prompt.
   Inspect the denied tool result; curriculum retrieval should still work.
4. Re-enable the tool and try again in another fresh conversation.

**What this shows:** Agent 365 sets the policy; AI Gateway enforces it.
A tool block returns HTTP 200 with JSON-RPC `isError: true`, not an HTTP failure.
To block the entire MCP server instead, use **Block** on its details page.

### Disable the agent

Use an **AI Administrator** or **Global Administrator** account; activate its role
if your tenant uses PIM.

1. Open **Agents > All agents > Registry > algebra2-tutor**.
2. Select **Block**, confirm **Block agent**, then **Save**.
3. Allow up to **10 minutes**, then try a fresh invocation. Under normal Foundry
   enforcement, the agent itself is unavailable.
4. Select **Unblock**, confirm **Unblock agent**, and **Save** to restore access.
   The agent must also remain enabled in Foundry.

Blocking preserves the definition and Azure resources. Older agents have an
enforcement exception; see **Observability notes** below.

## Under the hood

| Piece | Job |
| --- | --- |
| **Agent 365** | Agent inventory, identity context, activity analytics, and governance. |
| **Foundry** | Runs the GPT-5.6 Luna prompt tutor and supplies supported activity to A365. |
| **AI Gateway** | Routes model access and enforces policy for `getCourseInfo`. |
| **Azure AI Search** | Returns cited curriculum through a direct MCP connection. |
| **Application Insights** | Supports detailed runtime diagnostics with Log Analytics. |

<details>
<summary>Observability notes</summary>

- **Missing activity?** Check tenant licensing, activation, accepted terms, and
  Foundry's resource-level A365 data-collection setting. Generate a new invocation.
  An Application Insights connection does not activate A365.
- **Different views:** A365 analytics and Application Insights diagnostics are
  separate integrations. Not every raw trace or correlation field appears in both.
- **Control boundary:** Search MCP bypasses the gateway, so the demonstrated
  gateway tool block affects course info, not curriculum retrieval. Model routing
  through the gateway does not prohibit direct Foundry access.
- **Older agents:** Foundry agents created before **October 23, 2026 at 16:00 UTC**
  bypass Entra-state enforcement. Coordinate with their owner to disable them in
  Foundry rather than relying on an A365 block alone.
- **Hosted helper:** `hosted-agent` contains the optional `algebra2-helper`.
  It uses direct model access and has no curriculum tools. Hosted telemetry has
  additional configuration requirements; this walkthrough uses the prompt tutor.
  Registry visibility does not publish either agent as a Teams or Copilot app.

References: [A365 integration and enablement](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-365-integration),
[data collection](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-agent-365-data-collection),
[tool governance](https://learn.microsoft.com/azure/ai-gateway/agent-365),
[agent block/unblock](https://learn.microsoft.com/microsoft-agent-365/admin/agent-actions#block-or-unblock-agents),
[Foundry enforcement](https://learn.microsoft.com/azure/foundry/control-plane/govern-agent-infrastructure-entra-admin).

</details>

<details>
<summary>Deployment options</summary>

The gateway uses the **Standard** SKU. The Node.js 22 Function uses **Flex
Consumption**, no always-ready instances, and managed-identity storage access.
Anonymous blob and shared-key access are disabled; the storage public endpoint
must remain reachable. If tenant policy disables it, work with your administrator
on compliant networking rather than repeatedly toggling the setting.

Set these before provisioning when needed:

```powershell
# Host the Function and its storage in a different region.
azd env set AZURE_FUNCTION_LOCATION eastus2

# Reuse the project's existing Application Insights connection.
azd env set AZURE_APPLICATIONINSIGHTS_CONNECTION_NAME "<existing-connection-name>"
```

Use `azd up` for infrastructure and package updates, or `azd deploy course-info`
for Function code only. Rerun `python .\scripts\create_agent.py` to create a new
immutable tutor version after agent-configuration changes.
For a 403 immediately after provisioning, check RBAC propagation.

</details>

<details>
<summary>Authentication and connection details</summary>

Service-to-service calls use managed identity. The Entra-protected Function permits only
the gateway identity; its anonymous HTTP trigger avoids a separate Function key,
not Easy Auth. The gateway adapts OpenAPI to MCP with a static `getCourseInfo`
allowlist. No gateway API key or Function API client secret is needed.

Key azd outputs:

| Output | Use |
| --- | --- |
| `AZURE_AI_AGENT_MODEL` | Connected model reference: `<gateway>-model-gateway/algebra2-tutor`. |
| `AZURE_AI_GATEWAY_ENDPOINT` / `AZURE_AI_GATEWAY_MODEL` | Gateway root and model alias for direct clients. |
| `AZURE_AI_GATEWAY_MCP_ENDPOINT` | Course-info MCP endpoint. |
| `AZURE_STATIC_DATA_FUNCTION_ENDPOINT` / `AZURE_STATIC_DATA_API_CLIENT_ID` | Backend endpoint and Entra app client ID. |
| `APPLICATIONINSIGHTS_RESOURCE_ID` / `APPLICATIONINSIGHTS_CONNECTION_STRING` | Diagnostics resource and connection. |

Direct model clients append `default/models/openai/v1/responses` or
`default/models/openai/v1/chat/completions` to the gateway root. Signed-in users
request `https://ai.gateway.azure.com/Data.All`; app-only clients request
`https://ai.gateway.azure.com/.default`.
See [gateway authentication](https://ai.gateway.azure.com/docs/security/authenticate-entra).

</details>

<details>
<summary>Clean up</summary>

`azd down --purge` deletes the Azure resources. Entra registrations are
tenant-scoped: record `AZURE_STATIC_DATA_API_CLIENT_ID` first, then delete the
registration separately with `az ad app delete --id "<client-id>"`.

</details>
