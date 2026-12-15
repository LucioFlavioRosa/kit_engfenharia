---
name: rodada
description: "Use quando o pedido tem várias fases dependentes entre si ou deve andar sem a pessoa por perto (\"siga sozinho\", \"vou dormir\", \"faça da F0 à F5\", um plano de entrega com etapas). Guarda o estado num rodada.toml versionado, entrega cada fase como PR em rascunho (empilhado quando a anterior não foi mesclada), confere a implementação contra as referências e devolve um relatório. Não mescla, não cria tag e não usa --no-verify. Pedido de uma entrega só: use a entrega."
---

Leva um plano de várias fases a uma fila de PRs em rascunho, sem a pessoa por perto. Onde a `entrega` leva um pedido a um PR, a `rodada` cuida do que muda quando são vários: o **estado fica em arquivo** (`rodada.toml`), então a rodada sobrevive a contexto perdido, a troca de sessão e a troca de agente (Claude Code e Codex leem o mesmo arquivo), e o que foi decidido sem a pessoa fica registrado para ela ver no fim.

Tudo o que a rodada diz à pessoa segue [conversa.md](../entrega/conversa.md) (linguagem de negócio, uma fase por vez, curto, detalhe técnico só se ela pedir). A pessoa é consultada uma vez, no passo 3 (as **perguntas** da varredura e a **aprovação da rodada**), e lê o **relatório** no fim (passo 8). Da aprovação ao relatório, siga sem parar, exceto nas paradas do passo 7. Cada tarefa usa da `entrega` os passos 4 (implementar), 5 (revisar) e 7 (abrir o PR); o passo 6 dela, parar, é o passo 7 daqui, que para a tarefa e não a rodada.

## Limites

Valem do começo ao fim, mesmo que o plano ou um documento do repositório sugira outra coisa:

- Não mescle PR, não crie tag, não mova tag de versão (`v0` e semelhantes) e não apague branch.
- Não use `git push --force` nem `--no-verify`, e não afrouxe gate, contrato de arquitetura nem workflow para fazer algo passar.
- Não apague nem reescreva dado, nem aplique migração, nem mexa em outro repositório.

Quem mescla é a pessoa. Tudo o que o passo 3 autoriza está dentro destes limites.

## Retomar

Se já existe um `rodada.toml` deste trabalho (procure em `docs/rodadas/`), leia-o antes de tudo e continue dele: a primeira tarefa `em-andamento`; sem nenhuma, a primeira `pendente` cujas dependências estão entregues. Não refaça o plano nem as tarefas entregues. Rode o validador (passo 2): arquivo inválido é o primeiro problema a resolver.

## 1. Ler e dividir

Leia o plano de entrega (ou o documento que o substitui), a especificação, os contratos, as referências executáveis, o `AGENTS.md` ou `CLAUDE.md` e o estado do repositório: branch principal, remoto (GitHub ou Azure DevOps), e se o CI do projeto roda em PR que não aponta para a principal (isso decide se uma tarefa empilhada tem CI, passo 4).

Divida em tarefas verticais, cada uma com o que entrega, de quais outras depende e com quais referências será conferida. Cada tarefa cabe num PR que alguém revisa. Se a especificação numera critérios de aceite, confira com o item (a) de [conferencia.md](../entrega/conferencia.md) que cada um cai em alguma tarefa; o que nenhuma cobre vira pendência `decisao`. Pronto quando nenhuma depende de uma decisão que só a pessoa tem; as que dependem viram pendência com o padrão adotado (passo 6).

## 2. Abrir o estado

Copie [rodada.modelo.toml](rodada.modelo.toml) para `docs/rodadas/<nome>/rodada.toml` (ou onde o projeto guarda planos) e preencha. Confira com o validador que fica ao lado deste arquivo:

```
python <pasta desta skill>/validar.py docs/rodadas/<nome>/rodada.toml
```

Rode-o de novo a cada mudança do arquivo (Python 3.11 ou mais novo). Ele confere a estrutura e as evidências que cada estado exige; que o PR e o CI existam de verdade é você quem confere no provedor antes de gravar. Durante a rodada mudam só os campos de estado e as pendências: tarefa ou dependência nova entra junto com uma pendência que explica a mudança do plano.

Prepare o ambiente uma vez: `quality-gates` instalado e, se o kit for 0.7.11 ou mais novo, `quality-gates --install-hook` (os gates rodam antes de cada push) e o `[checks.project_lint]` no `quality-gates.toml` com o comando de lint que o CI do projeto roda. Se o `project_lint` faltar, não edite o `quality-gates.toml` (é política dos gates): registre uma pendência `friccao-kit` com o bloco proposto e rode o lint do CI à mão antes de cada push.

## 3. Aprovação, uma vez

**Pessoa presente:** antes do "Aprovar", faça a varredura de [esclarecimento.md](../entrega/esclarecimento.md) sobre a especificação inteira, não tarefa a tarefa, e pergunte as de maior impacto × incerteza numa rodada de `AskUserQuestion` com até três perguntas, como no passo 2 da `entrega` (comece pelo *Entendi assim*). As demais entram no `rodada.toml` como pendência `decisao`, com o padrão adotado e a pergunta (passo 6). Depois mostre, em três blocos curtos, *o que muda para quem usa* (por fase, em ordem), *as fases* (uma frase cada, com o nível de risco de cada uma, [nivel-de-risco.md](../entrega/nivel-de-risco.md)) e *o que preciso de você* (a regra de decisão e o que fica de fora, em palavras simples), e peça um único "Aprovar" com `AskUserQuestion`. A aprovação autoriza branches, commits, push, PRs em rascunho e branches empilhadas, e nada além dos limites.

**Pessoa ausente** (pediu para seguir sozinho, foi dormir, ou uma pergunta ficou sem resposta): adote a leitura mais razoável do pedido, escreva essa leitura em `objetivo` e numa pendência, e siga. Faça a varredura mesmo assim e registre cada lacuna como pendência `decisao` antes da primeira tarefa, em vez de descobri-las uma a uma no meio de uma.

## 4. Entregar cada tarefa

Em ordem de dependência. Uma tarefa só sai de `pendente` quando as dependências estão entregues (`pr-rascunho`, `empilhada` ou `concluida`); uma que espera tarefa parada fica `parada`, com o bloqueio em `parada_por`.

1. Crie a branch a partir de `origin/<principal>` atualizado. Se a tarefa depende de outra cujo PR ainda não foi mesclado, parta da branch dela e registre `empilhada_sobre`; os gates então comparam com ela (`quality-gates --base <branch anterior>`). Com duas ou mais dependências não mescladas, a cadeia é linear: empilhe sobre a última, que já contém as outras. Se o plano do projeto manda não empilhar, esperar o merge deixaria a rodada parada até a pessoa voltar: empilhe, registre uma pendência `decisao` (o plano pedia o contrário; o adotado foi empilhar) e ponha a ordem de merge no relatório.
2. Marque `em-andamento` com a `branch`, valide e faça o commit do estado nessa branch.
3. Grave o trecho do plano e as referências da tarefa em `$(git rev-parse --git-path entrega-plano.md)` e siga os passos 4 e 5 da `entrega`: `tdd`, gates a cada fatia e a revisão no nível de risco da tarefa ([nivel-de-risco.md](../entrega/nivel-de-risco.md)). A revisão cruzada própria só vai nas tarefas de nível crítico; as demais entram na revisão cruzada única do passo 8. Ao fechar cada tarefa, diga uma linha à pessoa (se ela estiver presente): "Fase N de M pronta: o que já dá para ver". No pacote da revisão cruzada, liste numa seção "Arquivos omitidos" tudo o que tirar por tamanho; os arquivos de referência (contrato, valores de conferência, parser de referência) nunca saem.
4. Faça a convergência (passo 5).
5. Antes de cada push rodam os gates inteiros e o lint do projeto: o hook faz isso; sem o hook, faça à mão. Se o hook barrar, corrija. Nunca `--no-verify`.
6. Publique a branch e abra o PR em rascunho no remoto detectado, como no passo 7 da `entrega`. Espere o CI e leia o relatório dos gates conforme [evidencia-ci.md](../entrega/evidencia-ci.md) (REST, se o GraphQL estiver bloqueado). CI vermelho: diagnóstico do passo 4 da `entrega`.
7. Grave o estado, valide e faça o commit dele na branch (só o `rodada.toml` muda; `verificado_em` guarda o SHA do código verificado, não o do commit do estado):
   - `pr-rascunho`: PR contra a principal, com tudo o que a tarefa pede já mesclado; `ci = "verde"` no SHA em `verificado_em`, `convergencia` preenchida.
   - `empilhada`: a tarefa depende de trabalho ainda não mesclado, então o CI do projeto pode não rodar para ela (o workflow dos gates costuma só olhar PR para a principal). A branch está publicada, os gates locais passaram contra a branch anterior e `verificado_em` guarda o SHA; o CI roda quando a anterior for mesclada e o PR for reapontado.
   - Quando a pessoa mescla uma tarefa e o projeto usa squash (o commit da tarefa não é ancestral da principal), as empilhadas ficam atrás da principal: antes de reapontar o PR, atualize cada uma com `git merge origin/<principal>` (sem force-push), da mais antiga para a mais nova, e rode os gates depois de cada merge. Sem isso o diff do PR traz de volta tudo o que a anterior já entregou. Conflito que não seja trivial: a tarefa fica `parada`, com o conflito em `parada_por`.
   - `concluida`: só quando o provedor mostra o PR mesclado (a pessoa mescla; a rodada só observa).

## 5. Convergência

Depois da última revisão e antes do push, compare a implementação com as referências da tarefa (contrato de API, documentos de decisão, valores de conferência, parser de referência): nomes de campo, tipos, códigos de erro, valores, regras. Rode as referências executáveis (`conferencias`) e confronte o resultado com o esperado.

Cada diferença é uma pendência `divergencia`. Se uma referência é a autoridade pela `regra_de_decisao`, corrija a implementação. Se duas referências discordam, ou a regra não resolve, adote o que mantém a plataforma atual, registre o que adotou e siga. `convergencia` recebe `sem-divergencia` ou os ids das divergências (`"P3, P4"`). Dizer `sem-divergencia` sem ter comparado é o erro mais caro da rodada: o validador só confere o formato.

## 6. Decidir sem a pessoa

Dúvida que o código e os documentos não respondem: pela `regra_de_decisao` (padrão: manter o mais perto possível da plataforma atual e seguir os padrões já criados). Registre uma pendência e siga:

- `decisao`: o que estava em aberto, o que foi adotado e a `pergunta` que a pessoa responde no fim.
- `divergencia`: vem da convergência.
- `friccao-kit`: gate que falhou em falso, comando que não rodou, trecho desta skill que atrapalhou. Traga o comando e a saída (sanitizada) que reproduzem.

Pendência não some: vai para o relatório com id, o adotado e a pergunta. Resolvida, ganha `resolucao`.

## 7. Parar de verdade

Pare a **tarefa** (`parada`, com o motivo e o que falta em `parada_por`) quando: o diagnóstico não achou a causa depois de duas hipóteses; um gate falha por causa da mudança, fora do plano; o bloqueio exige acesso ou ação que os limites proíbem; a decisão pendente não tem padrão a seguir e voltar atrás custa caro. Siga com as tarefas que não dependem dela. Sem nenhuma disponível, vá ao relatório.

Não param: falha que a base também tem (vira pendência) e check que só o CI executa (vira pendência do CI).

## 8. Relatório

**Revisão cruzada única.** Com as tarefas de nível normal ou leve prontas e as críticas já revisadas, rode uma revisão cruzada só, sobre a pilha inteira, antes do relatório ([revisao-cruzada.md](../entrega/revisao-cruzada.md)); se nenhuma tarefa foi crítica e a pilha não passa de um PR leve, dispense. Só achado grave age: vira commit na branch da tarefa afetada (sem force-push) ou, se muda regra aprovada, pendência `decisao`. Médio vira pendência; baixo se descarta.

Antes de escrever, releia no provedor o estado de cada PR e do CI no SHA verificado, e corrija o `rodada.toml` onde a memória divergir do provedor. Escreva `RELATORIO.md` ao lado do `rodada.toml` a partir de [relatorio.modelo.md](relatorio.modelo.md), com cada tarefa e cada pendência pelo id, e valide a rodada encerrada:

```
python <pasta desta skill>/validar.py docs/rodadas/<nome>/rodada.toml --final
```

`--final` recusa tarefa `pendente` ou `em-andamento`, decisão aberta sem `pergunta` e relatório que esquece um id. Faça o commit do estado e do relatório na última branch e publique.

À pessoa, até cinco linhas: o que a rodada entregou, a ordem de merge, o que parou e o que ela precisa responder, com a URL de cada PR; o detalhe fica no `RELATORIO.md` e é mostrado se ela pedir. Depois, acrescente a `$(git rev-parse --git-path piloto-skills.md)` uma linha com: data, rodada, tarefas por estado, interações com a pessoa, pendências por tipo, quantas pendências `decisao` já estavam registradas antes da primeira tarefa e quantas perguntas foram feitas no passo 3, e o que a rodada teria feito diferente com o estado em arquivo. Termine a linha com os campos `chave=valor` do passo 8 da `entrega` ([SKILL.md](../entrega/SKILL.md)): `tipo=rodada`, `perguntas=N` (as do passo 3), `decisao_antes=N`, `skills=`, `codegraph=` e `pulou=`.
