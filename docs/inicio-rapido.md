# Primeiro uso da versão 2.1.0

Instale uma vez em cada ambiente de desenvolvimento. O responsável pelo projeto
prepara os arquivos compartilhados e confere a proposta antes de incorporá-la
ao Git. Quem recebe o projeto já configurado começa pelo diagnóstico.

## 1. Instalar e conferir

Use Git, Python 3.11 ou posterior, Node.js e npx. Para o front, prefira Node 22.
Entre no repositório consumidor e ative o ambiente virtual do projeto, com as
dependências de desenvolvimento instaladas. Após a publicação da tag, o comando
abaixo fixa a versão 2.1.0. Antes disso, instale o [wheel local](versao-2.1.0.md#atualização-e-reversão).
As referências de CI a `v2.1.0` também exigem a tag publicada.
Para acompanhar a linha 2 nas próximas instalações, use `@v2`.

```bash
python -m pip install "quality-gates @ git+https://github.com/LucioFlavioRosa/kit_engfenharia@v2.1.0#subdirectory=gates"
quality-gates init --dry-run
quality-gates init
quality-gates doctor
```

Em um clone já preparado, execute apenas a instalação do pacote e
`quality-gates doctor`. Se ainda não houver `origin/main`, informe uma referência
local válida com `--base`. Por exemplo, `quality-gates doctor --base HEAD` após
o primeiro commit. O diagnóstico aceita `--json`, não chama modelos, não instala
programas e não verifica login. O retorno 2 indica uma pendência obrigatória.
Avisos identificam recursos opcionais ou arquivos personalizados. Um diagnóstico
pronto não substitui os testes.

O instalador detecta a linguagem, localiza o código, procura `tests` ou `test`
em Python e prepara `quality-gates.toml`. Em projeto misto, escolha o módulo
e a pasta. Exemplos para projetos diferentes.

```bash
quality-gates init --language python --source app
quality-gates init --language typescript --source src
quality-gates init --language datascience --source modelos
```

Se o módulo ou diretório já estiver definido no TOML, ele prevalece. O núcleo
sem módulo continua disponível pela [configuração manual](adocao.md).
Confira o script `test:coverage` do [front](modulo-front.md) ou a configuração
de [ciência de dados](modulo-ciencia-de-dados.md) quando aplicável.

### Se o diagnóstico pedir arquitetura

Mantenha a regra que já existe. Em um projeto novo, defina a fronteira que a
equipe de fato aprovou. Se `app.domain` não puder importar `app.ui`, por exemplo,
o comando seguinte gera um contrato do Import Linter.

```bash
quality-gates init --forbid app.domain:app.ui
```

Em TypeScript, `quality-gates init --forbid src/domain:src/ui` gera a regra
equivalente para o dependency-cruiser. Informe caminhos de diretórios. A mesma
regra pode ser reaplicada. Para contratos complexos, edite a configuração do
projeto. O kit não inventa uma fronteira só para fazer o gate passar.

## 2. Escolher o perfil

`--tier` escolhe o fluxo de trabalho. `--language` escolhe o módulo. São
decisões independentes.

| Perfil | O que instala e habilita |
|---|---|
| `essencial` | Gates, orientações, configuração de prevenção de duplicação e servidores MCP. Para equipes que mantêm seu próprio fluxo de testes. |
| `recomendado` | Padrão de um projeto novo. Acrescenta entrega, rodada, TDD e revisão de código nos dois agentes. Permite ativar a revisão estruturada. |
| `completo` | Inclui o recomendado e o comando integrado de calibração offline das três partições. |

O arquivo `.quality-kit.json` registra perfil, clientes, versão e hashes dos
arquivos gerenciados. Revise-o junto com os arquivos gerados. O manifesto não
contém a conversa nem credenciais. A troca de perfil preserva arquivos, skills
e políticas instalados anteriormente. Remova itens antigos conscientemente,
em uma alteração revisada, se a equipe decidir desativá-los. Os comandos
independentes da versão anterior continuam disponíveis.

### Claude Code e Codex

O padrão `--agent both` prepara os dois clientes. Se apenas um for usado,
escolha `--agent claude` ou `--agent codex`. As mesmas quatro skills são
instaladas a partir do pacote, com licença e origem das dependências. Se a
pasta de uma skill já pertence ao projeto, o kit a preserva.

| Cliente | Skills | Configuração do projeto |
|---|---|---|
| Claude Code | [.claude/skills](https://code.claude.com/docs/en/skills) | [Servidores em .mcp.json](https://code.claude.com/docs/en/mcp) e `CLAUDE.md` com `@AGENTS.md` |
| Codex | [.agents/skills](https://developers.openai.com/codex/skills/) | [Servidores em .codex/config.toml](https://developers.openai.com/codex/mcp/) em projetos confiáveis e `AGENTS.md` |

Revise os arquivos antes de confiar no projeto. Reabra a sessão e confira as
skills disponíveis. Configurações preexistentes são preservadas. Se necessário,
incorpore as instruções em `AGENTS.md` e `CLAUDE.md` e confira os MCPs manualmente.
O primeiro uso de ferramentas por npx pode exigir acesso ao registro npm.

### Ativar o índice de impacto

Para encontrar testes relacionados, disponibilize `codegraph` 1.6.7 no PATH.
O [guia de contexto](fluxo-v2.md) mostra como instalar a versão em uma pasta
isolada. Para criar ou sincronizar o índice local, use os comandos abaixo.

```bash
quality-gates init --index --dry-run
quality-gates init --index
```

A opção acrescenta `.codegraph/` ao `.gitignore` se necessário. Use
`codegraph sync` após alterações. A consulta local de impacto independe do
envio de contexto a provedores. Para enviar trechos adicionais, a política
precisa autorizar `codegraph_paths` explicitamente.

## 3. Trabalhar no dia a dia

```bash
quality-gates quick --plan
quality-gates quick
quality-gates
```

Use a prévia se quiser entender a decisão. A última linha executa os gates
completos antes de integrar. Não é preciso executar as três a cada edição.

| Resultado da prévia | Execução de `quick` |
|---|---|
| `static` | Somente documentação reconhecida ou nenhuma alteração. Executa os gates configurados com exceção do gate de testes e cobertura. |
| `targeted` | Executa os outros gates e depois os testes alterados ou relacionados. Uma falha no teste devolve erro. Não mede cobertura da mudança. |
| `full` | Executa os gates completos. Aplica-se em CI, risco crítico, remoção, política, sinais sensíveis ou impacto incerto. |

Para uma alteração de acesso, contratos ou dados, use `quality-gates quick --risk critical`.
O reconhecimento de termos sensíveis é heurístico. A classificação da equipe
continua necessária. O caminho parcial é local e não gera um relatório de
aprovação para a revisão. Mantenha `quality-gates` no CI.

A seleção automática usa o comando padrão do módulo Python com Pytest ou
Vitest local com script `vitest run --coverage` ou `vitest --coverage`.
Arquivos de teste alterados entram diretamente. Para módulos de produção,
cada arquivo precisa de testes relacionados em um índice atual. O limite é
16 arquivos de produção e 32 testes selecionados. Falta de índice confiável,
comandos personalizados e formatos desconhecidos em alterações de código
levam à execução completa.

## 4. Ativar revisão cruzada quando autorizada

Instalar as skills não autoriza enviar código. Para projetos que permitem
compartilhar o diff com os dois provedores, habilite o modo estruturado em
uma alteração revisada. O parâmetro acrescenta uma tabela somente quando ela
não existe. A lista automática permite os nove perfis sob seleção por risco.
Ajuste a política antes de usá-la. Uma tabela existente fica intacta.

```bash
quality-gates init --tier recomendado --with-review --dry-run
quality-gates init --tier recomendado --with-review
```

Após o commit, com a árvore limpa e o relatório fora do repositório, use
a mesma interface nos dois agentes. Exemplo para uma alteração crítica escrita
com Claude Code e revisada pelo Codex.

```bash
pasta=$(mktemp -d)
quality-gates --report-json "$pasta/gates.json"
quality-gates review "$pasta/gates.json" --spec docs/regra.md --author claude --risk critical --plan
quality-gates review "$pasta/gates.json" --spec docs/regra.md --author claude --risk critical --run --output "$pasta/revisao.json"
quality-comments summary "$pasta/revisao.json"
```

Use `--author codex` para inverter os papéis. Sem `--run`, o comando apenas
mostra a prévia. O nível `light` dispensa a chamada. Em `normal`, uma passagem
cruzada exige `--grave` ou `--dispute caminho:linha`. A política crítica avalia
todos os sinais aplicáveis. Veja [revisão cruzada](revisao-cruzada.md) para
os critérios do Judge. O resumo é local até uma publicação explícita.

## 5. Atualizar ou reverter

Com uma versão já instalada, `quality-gates update --dry-run` lista os
arquivos gerenciados que mudariam. `quality-gates update` sincroniza as
skills e configurações com esse pacote, sem buscar versões na rede. Arquivos
editados pela equipe são preservados. O comando pode repor arquivos ausentes.
O TOML de política e o workflow de CI não recebem atualizações automáticas.

Para trocar o pacote e sincronizar em uma operação, use um wheel local de
origem confiável com suporte à adoção integrada, dentro de um ambiente virtual.

```bash
quality-gates update --wheel /caminho/quality_gates-2.1.0-py3-none-any.whl --dry-run
quality-gates update --wheel /caminho/quality_gates-2.1.0-py3-none-any.whl
quality-gates doctor
```

A prévia de `--wheel` mostra versão e operações. A procedência do arquivo deve
ser verificada pela equipe. O instalador verifica dependências, não baixa novas
versões e executa o comando de sincronização da versão instalada. Se a nova
versão exigir outra dependência, prepare um ambiente com os requisitos antes
de tentar novamente.

Antes de migrar, preserve o wheel anterior e o commit com as configurações
aprovadas. Para voltar a uma versão com suporte a `update`, forneça o wheel
anterior. Para as linhas v0 e v1, reinstale o pacote com pip. Restaure
também os arquivos e referências do projeto pelo [procedimento de reversão](adocao.md#piloto-e-reversão).
A troca do pacote por si só não desfaz as alterações no consumidor.

## 6. CI e calibração

`quality-gates init --ci github --ref v2.1.0` cria o workflow apenas se ele
ainda não existir. No Azure, use `quality-gates init --ci azure --ref v2.1.0`.
Para acompanhar a linha 2, use `--ref v2`. O GitHub também aceita um SHA
completo do kit. Confira a conexão de serviço, a branch de
destino, comandos de instalação, serviços e proteção de branches. Projetos com
banco ou emulador devem seguir o [modelo com serviços](adocao.md#projeto-no-github).
O instalador não habilita proteção de branch nem envia arquivos ao servidor.

No perfil completo, compare as respostas gravadas fora dos PRs. Por exemplo,
ao trocar uma política de revisão ou na retrospectiva mensal.

```bash
quality-gates calibrate --split development
quality-gates calibrate --split regression
quality-gates calibrate --split holdout
quality-history report --days 30
```

A reprodução não usa IA. O histórico depende de revisões reais registradas
localmente. A reserva atual já foi usada. Para nova medição ao vivo, veja os
[limites e o método do benchmark](benchmark-v2.md).
