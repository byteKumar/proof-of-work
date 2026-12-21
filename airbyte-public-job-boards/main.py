"""Run the public job boards connector locally: python main.py <spec|check|discover|read> ...

Same command-line protocol as any Airbyte source; the connector itself is manifest.yaml.
"""
import sys
from pathlib import Path

from airbyte_cdk.entrypoint import launch
from airbyte_cdk.sources.declarative.yaml_declarative_source import YamlDeclarativeSource

MANIFEST = Path(__file__).with_name("manifest.yaml")


def build_source(config=None, catalog=None, state=None):
    return YamlDeclarativeSource(path_to_yaml=str(MANIFEST), config=config, catalog=catalog, state=state)


if __name__ == "__main__":
    args = sys.argv[1:]
    config = None
    if "--config" in args:
        import json
        config = json.loads(Path(args[args.index("--config") + 1]).read_text())
    launch(build_source(config=config), args)
