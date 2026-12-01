"""Create a Search index, upload the lessons, and configure Foundry IQ."""

import argparse
import base64
from pathlib import Path

from common import Client, ROOT, configuration, search_url


def documents(directory):
    files = sorted(Path(directory).glob("*.md"))
    if len(files) != 5:
        raise ValueError("The curriculum must contain exactly five Markdown lessons.")
    result = []
    for path in files:
        content = path.read_text(encoding="utf-8").strip()
        if not content.startswith("# ") or "\n" not in content:
            raise ValueError(f"Lesson {path.name} needs a heading and content.")
        result.append({
            "@search.action": "mergeOrUpload",
            "id": base64.urlsafe_b64encode(path.name.encode()).decode().rstrip("="),
            "title": content.splitlines()[0][2:],
            "content": content,
            "filename": path.name,
        })
    return result


def load(config, client, directory):
    lessons = documents(directory)
    index_name = config["AZURE_SEARCH_INDEX_NAME"]
    source_name = config["AZURE_KNOWLEDGE_SOURCE_NAME"]
    client.request("PUT", search_url(config, f"indexes/{index_name}"),
                   "https://search.azure.com", {
                       "name": index_name,
                       "fields": [
                           {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
                           {"name": "title", "type": "Edm.String", "searchable": True},
                           {"name": "content", "type": "Edm.String", "searchable": True},
                           {"name": "filename", "type": "Edm.String", "filterable": True},
                       ],
                       "semantic": {
                           "defaultConfiguration": "curriculum",
                           "configurations": [{
                               "name": "curriculum",
                               "prioritizedFields": {
                                   "titleField": {"fieldName": "title"},
                                   "prioritizedContentFields": [{"fieldName": "content"}],
                               },
                           }],
                       },
                   })
    uploaded = client.request(
        "POST", search_url(config, f"indexes/{index_name}/docs/index"),
        "https://search.azure.com", {"value": lessons},
    )
    if not client.dry_run:
        statuses = uploaded.get("value", [])
        if (len(statuses) != len(lessons)
                or any(item.get("status") is not True for item in statuses)):
            raise RuntimeError("One or more curriculum documents failed to index; rerun the loader.")
    client.request("PUT", search_url(config, f"knowledgesources/{source_name}"),
                   "https://search.azure.com", {
                       "name": source_name,
                       "kind": "searchIndex",
                       "description": "Five Algebra 2 curriculum lessons with practice answers.",
                       "searchIndexParameters": {
                           "searchIndexName": index_name,
                           "semanticConfigurationName": "curriculum",
                           "sourceDataFields": [
                               {"name": name} for name in ("id", "title", "content", "filename")
                           ],
                       },
                   })
    client.request(
        "PUT", search_url(config, f"knowledgebases/{config['AZURE_KNOWLEDGE_BASE_NAME']}"),
        "https://search.azure.com", {
            "name": config["AZURE_KNOWLEDGE_BASE_NAME"],
            "knowledgeSources": [{"name": source_name}],
            "retrievalReasoningEffort": {"kind": "minimal"},
            "outputMode": "extractiveData",
        },
    )
    return len(lessons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print requests; no login or network calls.")
    parser.add_argument("--curriculum", type=Path, default=ROOT / "curriculum")
    args = parser.parse_args()
    count = load(configuration(args.dry_run), Client(args.dry_run), args.curriculum)
    print(f"{'Planned' if args.dry_run else 'Uploaded'} {count} lessons and configured the knowledge base.")


if __name__ == "__main__":
    main()
