"""Lista o catálogo instalado sem ler configuração do projeto nem chamar um modelo."""

import json

from . import REGISTRY

if __name__ == "__main__":
    print(json.dumps(REGISTRY.catalog(), indent=2, ensure_ascii=False))
