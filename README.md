# Algebra 2 tutor with Microsoft Foundry IQ

Deploy a GPT-5.6 Luna tutor grounded in five Algebra 2 lessons using Azure AI Search.

## 1. Deploy infrastructure

Install [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli),
[Azure Developer CLI](https://learn.microsoft.com/azure/developer/azure-developer-cli/install-azd),
and Python 3.10+. No Python packages are required.
Use an Azure subscription with resource creation and role-assignment permissions
(such as Owner) and GPT-5.6 Luna quota in North Central US.
These commands create billable resources.

Run in **PowerShell from the repository root**:

```powershell
az login
az account set --subscription "<subscription-id>"
azd auth login

azd env new algebra2-dev --subscription (az account show --query id -o tsv) --location northcentralus
azd env set AZURE_PRINCIPAL_ID (az ad signed-in-user show --query id -o tsv)
azd provision
```

Sign in to the same tenant in both CLIs. Provisioning creates Foundry, its project,
the model deployment, Search, workspace-based Application Insights with 30-day
Log Analytics retention, the project's Search and Application Insights connections,
and access roles. The project identity receives Log Analytics Reader on Application
Insights. The Application Insights resource ID and connection string are exported
as `APPLICATIONINSIGHTS_RESOURCE_ID` and `APPLICATIONINSIGHTS_CONNECTION_STRING`.
For an existing environment, rerun `azd provision` to add these monitoring resources.

## 2. Load the knowledge base and create the agent

```powershell
python .\scripts\load_data.py
python .\scripts\create_agent.py
```

The first script uploads the five lessons and creates the knowledge base.
The second creates `algebra2-tutor` and saves its version locally.
If you get a 403 immediately after provisioning, allow a few minutes for access
roles to propagate, then rerun the failed script.

## 3. Confirm grounding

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

## View and manage the agent in Agent 365

With Agent 365 enabled in the same tenant, the Foundry prompt agent automatically
appears under **Agents > All agents > Registry** in the
[Microsoft 365 admin center](https://admin.microsoft.com/). No separate agent
registration script is needed.

- **Enable Agent 365:** Follow the
  [licensing, administrator activation, and terms acceptance steps](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-365-integration#enablement-and-data-collection).
- **Explore the agent:** Review its identity, ownership, tools, and available
  activity data. See [Foundry integration and supported capabilities](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-365-integration).
- **Control availability:** Administrators can block or unblock the agent.
  Changes can take up to 10 minutes to affect runtime availability.
  See [Manage Foundry agent availability](https://learn.microsoft.com/azure/foundry/control-plane/govern-agent-infrastructure-entra-admin).

Registry visibility does not publish the tutor as a Teams or Microsoft 365 Copilot app.

## Minimal hosted agent

The `hosted-agent` directory contains `algebra2-helper`, a small Python hosted
agent using the same Foundry project and model. Unlike `algebra2-tutor`, it
has no curriculum retrieval or tools. See `hosted-agent\README.md` for local
run and deployment instructions.

When finished, `azd down --purge` deletes the deployed resources.
