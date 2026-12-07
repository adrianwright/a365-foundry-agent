"""Resolve the baseline or optimizer candidate into model request settings."""

from pathlib import Path

from azure.ai.agentserver.optimization import load_config, load_skills_from_dir
from openai.types.responses.response_create_params import ResponseCreateParamsNonStreaming


def model_settings() -> ResponseCreateParamsNonStreaming:
    config = load_config()
    if config is None or not config.model or not config.instructions:
        raise ValueError("Optimizer configuration must define a model and instructions.")

    skills = {skill.name: skill for skill in config.skills}
    if config.skills_dir:
        skills.update({
            skill.name: skill for skill in load_skills_from_dir(Path(config.skills_dir))
        })
    instructions = [config.compose_instructions()]
    # Eagerly include text-only skills: no file-reading tool or code execution.
    for skill in skills.values():
        instructions.append(f"## Skill: {skill.name}\n{skill.description}\n\n{skill.body}")

    settings: ResponseCreateParamsNonStreaming = {
        "model": config.model,
        "instructions": "\n\n".join(instructions),
    }
    if config.temperature is not None:
        settings["temperature"] = config.temperature
    return settings
