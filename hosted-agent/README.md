<!-- Begin standard disclaimer — do not modify -->
**IMPORTANT!** All samples and other resources made available in this GitHub repository ("samples") are designed to assist in accelerating development of agents, solutions, and agent workflows for various scenarios. Review all provided resources and carefully test output behavior in the context of your use case. AI responses may be inaccurate and AI actions should be monitored with human oversight. Learn more in the transparency note for [Agent Service](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/agents/transparency-note).

Agents, solutions, or other output you create may be subject to legal and regulatory requirements, may require licenses, or may not be suitable for all industries, scenarios, or use cases. By using any sample, you are acknowledging that any output created using those samples are solely your responsibility, and that you will comply with all applicable laws, regulations, and relevant safety standards, terms of service, and codes of conduct.

Third-party samples contained in this folder are subject to their own designated terms, and they have not been tested or verified by Microsoft or its affiliates.

Microsoft has no responsibility to you or others with respect to any of these samples or any resulting output.
<!-- End standard disclaimer -->

# Simple hosted Algebra 2 helper

`algebra2-helper` is a minimal Python hosted agent in the same Foundry project
as `algebra2-tutor`. It calls the existing `gpt-5.6-luna` deployment with a short
algebra-tutoring instruction. It has no tools, Search, or curriculum retrieval.
The Responses SDK handles hosting and tracing.

The implementation is in `src\hello-world-python-responses\main.py`, adapted
from the official Foundry Hello World Responses sample. Dependencies are
declared in that directory's `pyproject.toml`.

## Agent Optimizer integration

The agent calls the official `azure-ai-agentserver-optimization` SDK's
`load_config()` at startup. Its baseline lives beside `main.py`:

```text
.agent_configs\baseline\
  metadata.yaml
  instructions.md
  skills\algebra-tutoring\SKILL.md
```

Edit `metadata.yaml` to change the agent's model deployment; an azd model
environment variable does not override this optimizer baseline.
Instructions and the text-only tutoring skill are external files, not
hard-coded fallbacks. Skill bodies are included in the model instructions;
they never execute code or grant filesystem tools.

The SDK resolves inline optimizer configuration, remote candidates, or local
candidate directories before falling back to the baseline. Both inline and
downloaded skill content are consumed. Candidate temperature is forwarded
only when supplied; the baseline preserves the model's default sampling.
Missing model/instructions fail startup. There is deliberately no `tools.json`
because this agent has no function tools to optimize.

The separate `GPT-5.4` deployment is available for optimizer reasoning and
evaluation; normal tutoring continues to use `gpt-5.6-luna`. Its reproducible
deployment is declared in `infra\optimizer-model.bicep`. The Foundry project
identity has Monitoring Reader on its connected Application Insights resource;
the parent infrastructure declares that role for newly provisioned resources.

Evaluation inputs are intentionally left to the optimizer's defaults rather
than pinning a dataset or generating an evaluation suite. When ready to start
a paid run, from this directory:

```powershell
azd ai agent optimize algebra2-helper --eval-model GPT-5.4 --optimize-model GPT-5.4
```

Review the run's evaluation choices before submission. After reviewing a
candidate, apply it locally and review the resulting source diff before
deploying:

```powershell
azd ai agent optimize apply --candidate "<candidate-id>"
azd deploy algebra2-helper --no-prompt
```

Do not configure `OPTIMIZATION_*` overrides in `azure.yaml`; the optimizer
supplies those for candidate runs. Keep `.agent_configs` in the deployment
package. Optimizer/evaluation jobs have not been started by this setup.

## Run locally

From this directory, with Azure CLI and azd authenticated:

```powershell
azd ai agent run algebra2-helper --no-client
```

In another terminal in this directory:

```powershell
azd ai agent invoke algebra2-helper --local "Solve x^2 - 5x + 6 = 0."
```

## Deploy and invoke

Stop the local server, then run:

```powershell
azd deploy algebra2-helper --no-prompt
azd ai agent invoke algebra2-helper "Solve x^2 - 5x + 6 = 0."
```

The local azd environment targets the existing `algebra2` Foundry project.
Do not run `azd provision` or `azd down` here: infrastructure is managed by
the parent repository. Deployment uses Python code upload, not a local Docker
build. Hosted compute and model calls are billable.

Open the agent in Foundry to explore **Traces**.
