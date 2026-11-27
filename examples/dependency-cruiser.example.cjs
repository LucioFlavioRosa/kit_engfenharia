// Modulo de front: copie para a raiz do projeto como .dependency-cruiser.cjs e ajuste as
// pastas. E a estrutura inicial escrita como regra; o gate de arquitetura falha se o
// arquivo nao existir.

module.exports = {
  forbidden: [
    {
      name: "funcionalidades-independentes",
      comment: "Uma funcionalidade nao importa outra. O que for comum vai para src/shared.",
      severity: "error",
      from: { path: "^src/features/([^/]+)/" },
      to: { path: "^src/features/([^/]+)/", pathNot: "^src/features/$1/" },
    },
    {
      name: "shared-nao-conhece-funcionalidades",
      comment: "Dependencia so desce: o codigo compartilhado nao importa funcionalidades.",
      severity: "error",
      from: { path: "^src/shared/" },
      to: { path: "^src/features/" },
    },
    {
      name: "sem-ciclos",
      severity: "error",
      from: {},
      to: { circular: true },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" }, // as regras valem para o codigo do projeto
    tsPreCompilationDeps: true, // conta tambem os imports so de tipo
    // Se o projeto usa atalhos de import (por exemplo `@/` para `src/`), aponte para o
    // tsconfig que os declara:
    // tsConfig: { fileName: "tsconfig.app.json" },
  },
};
