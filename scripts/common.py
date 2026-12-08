"""Shared keyless REST client and configuration for the sample scripts."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]
SEARCH_API_VERSION = "2025-11-01-preview"
AGENT_API_VERSION = "v1"
CONNECTION_NAME = "algebra2-knowledge"
COURSE_INFO_CONNECTION_NAME = "algebra2-course-info"


def configuration(dry_run=False):
    values = {}
    if not dry_run:
        try:
            result = subprocess.run(
                [shutil.which("azd") or "azd", "env", "get-values", "--output", "json"],
                check=True, capture_output=True, text=True,
            )
            values = json.loads(result.stdout)
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
    defaults = {
        "AZURE_SEARCH_ENDPOINT": "https://example.search.windows.net",
        "AZURE_AI_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/algebra2",
        "AZURE_AI_PROJECT_RESOURCE_ID": (
            "/subscriptions/00000000-0000-0000-0000-000000000000"
            "/resourceGroups/example/providers/Microsoft.CognitiveServices"
            "/accounts/example/projects/algebra2"
        ),
        "AZURE_AI_MODEL_DEPLOYMENT_NAME": "gpt-5.6-luna",
        "AZURE_AI_AGENT_MODEL": "example-model-gateway/algebra2-tutor",
        "AZURE_AI_GATEWAY_MCP_ENDPOINT": (
            "https://example.ai.gateway.azure.com/default/toolservers/course-info/mcp"
        ),
        "AZURE_SEARCH_INDEX_NAME": "algebra2-lessons",
        "AZURE_KNOWLEDGE_SOURCE_NAME": "algebra2-curriculum",
        "AZURE_KNOWLEDGE_BASE_NAME": "algebra2",
        "AZURE_AI_AGENT_NAME": "algebra2-tutor",
    }
    config = {}
    for key, default in defaults.items():
        value = os.environ.get(key) or values.get(key)
        if not value and not dry_run:
            raise ValueError(f"Set {key}, or select an azd environment with provisioned outputs.")
        config[key] = value or default
    for key, suffix in (
        ("AZURE_SEARCH_ENDPOINT", ".search.windows.net"),
        ("AZURE_AI_PROJECT_ENDPOINT", ".services.ai.azure.com"),
        ("AZURE_AI_GATEWAY_MCP_ENDPOINT", ".ai.gateway.azure.com"),
    ):
        endpoint = urlsplit(config[key])
        if (endpoint.scheme != "https" or not endpoint.hostname
                or not endpoint.hostname.endswith(suffix)
                or endpoint.username or endpoint.password or endpoint.port
                or endpoint.query or endpoint.fragment):
            raise ValueError(f"{key} must be a public Azure HTTPS endpoint.")
        config[key] = config[key].rstrip("/")
    for key in (
        "AZURE_SEARCH_INDEX_NAME", "AZURE_KNOWLEDGE_SOURCE_NAME",
        "AZURE_KNOWLEDGE_BASE_NAME", "AZURE_AI_AGENT_NAME",
    ):
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", config[key]):
            raise ValueError(f"Invalid resource name in {key}.")
    if not re.fullmatch(
        r"/subscriptions/[0-9a-fA-F-]{36}/resourceGroups/[^/?#]+"
        r"/providers/Microsoft\.CognitiveServices/accounts/[^/?#]+/projects/[^/?#]+",
        config["AZURE_AI_PROJECT_RESOURCE_ID"],
    ):
        raise ValueError("Invalid AZURE_AI_PROJECT_RESOURCE_ID.")
    return config


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.tokens = {}
        self.opener = build_opener(NoRedirect())

    def request(self, method, url, resource, body=None):
        if self.dry_run:
            print(json.dumps({"method": method, "url": url, "body": body}, indent=2))
            return {}
        if resource not in self.tokens:
            result = subprocess.run(
                [shutil.which("az") or "az", "account", "get-access-token", "--resource", resource,
                 "--query", "accessToken", "--output", "tsv"],
                check=True, capture_output=True, text=True,
            )
            self.tokens[resource] = result.stdout.strip()
        request = Request(
            url, method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={
                "Authorization": "Bearer " + self.tokens[resource],
                "Content-Type": "application/json",
            },
        )
        try:
            with self.opener.open(request, timeout=180) as response:
                data = response.read()
                return json.loads(data) if data else {}
        except HTTPError as error:
            raise RuntimeError(
                f"{method} failed with HTTP {error.code}. Check Azure RBAC propagation, "
                "region/model availability, API support, and resource configuration."
            ) from None


def search_url(config, path):
    return f"{config['AZURE_SEARCH_ENDPOINT']}/{path}?api-version={SEARCH_API_VERSION}"
