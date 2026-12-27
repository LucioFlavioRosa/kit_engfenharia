# Registro de revisores

O registro da etapa 11 do [roadmap](roadmap.md) mantém `general` ativo por padrão.
A candidata `1.4.0rc1` oferece [nove especialistas](especialistas.md) com
especificação obrigatória. O projeto pode fixar módulos em `specialists` e
permitir [seleção por risco](selecao-por-risco.md) em `auto_specialists`.

## No dia a dia

Se você usa a [revisão cruzada](revisao-cruzada.md), mantenha sua configuração.
Quando Claude implementa, Codex revisa e Claude avalia os candidatos encaminhados.
Quando Codex implementa, os papéis se invertem. O módulo define o que revisar.
O provedor define qual CLI faz essa revisão.

Para consultar o catálogo a partir do checkout do kit, use um ambiente Python isolado.

```bash
python -m pip install ./gates
python -m quality_gates.reviewers
```

O segundo comando imprime JSON com identificador, responsabilidade, ativação, dados
de entrada, requisitos, categorias e versão de cada módulo instalado. Funciona fora
de um repositório e sem autenticação. Não executa revisão nem consome tokens.

As duas chaves opcionais de `quality-gates.toml` aceitam listas de IDs de
especialistas instalados. A lista vazia equivale a omitir a chave. Em projetos com
revisão estruturada, a tabela de referência para esta candidata é a seguinte.

```toml
[cross_review]
judge = true
specialists = []
auto_specialists = []
```

Não repita a tabela se ela já existir. O kit inclui `general` automaticamente.
IDs desconhecidos, repetidos ou reservados interrompem a leitura da configuração antes
da primeira chamada. A lista não aceita comandos, caminhos, instruções ou código externo.
Ao voltar à etapa 12, retire `auto_specialists`. Para experimentar lógica, use `specialists = ["logic"]`. Ao voltar à `1.3.0rc1`,
retire os demais IDs. Na etapa 11 use uma lista vazia. Para versões anteriores,
remova a chave.

## Como o kit revisa uma mudança

1. A política de [risco da revisão](revisao-cruzada.md#executar) tem prioridade.
   Se dispensar a revisão, nenhum módulo chama o provedor.
2. Numa revisão elegível, o kit seleciona `general` e os especialistas habilitados
   na ordem definida pelo registro. Se faltar um requisito de um módulo, só ele
   é dispensado. Os demais continuam.
3. Cada módulo ativo recebe sua própria chamada ao CLI do revisor. O kit compartilha
   os dados declarados pelo módulo, sem enviar a resposta de outro revisor.
   A implementação anterior e a nova fazem parte de toda chamada. Verifique as
   regras de compartilhamento do projeto antes de usar os CLIs.
4. O kit valida todas as respostas antes de julgar. Um relato precisa apontar
   uma linha adicionada e usar uma das categorias declaradas pelo seu módulo.
   O kit atribui o provedor e o identificador de cada ocorrência.
5. O filtro exato roda uma vez sobre todos os candidatos. A
   [deduplicação semântica](deduplicacao-semantica.md) continua opcional e
   desligada por padrão. As regras de julgamento e de verificação cega seguem
   as da revisão cruzada. A saída preserva o resultado dos gates.

**Exemplo de teste.** Se o generalista e outro módulo relatarem o mesmo erro no
mesmo ponto com evidência idêntica e mesma categoria, a auditoria mostra dois IDs
e duas origens. O filtro encaminha apenas o representante ao Judge. A decisão da
cópia aponta para ele em `duplicate_of`.

Cada módulo adicional que efetivamente rodar custará uma chamada de geração.
Achados inéditos podem exigir mais julgamentos. A configuração padrão desta
etapa mantém a quantidade de chamadas da etapa 10.

## Como auditar

No JSON da revisão, `cross_review.reviewer` identifica o provedor. O campo
`cross_review.reviewers` lista os módulos considerados com `id`, `version`,
`status` e `finding_ids`. Os IDs remetem a `cross_review.original.findings`.
O campo `check` de cada módulo concluído resume o que foi verificado. O campo
anterior `cross_review.check` continua sendo o resumo do generalista.
As chamadas de geração em `cross_review.calls` incluem `reviewer_id`.

| Estado do módulo | Interpretação |
|---|---|
| `completed` | Resposta válida. Pode ter zero candidatos. |
| `skipped` | Dispensa por risco, política, sinais da mudança ou falta de contexto. Veja os [motivos](selecao-por-risco.md#auditoria). |
| `incomplete` | O módulo falhou, excedeu o tempo ou retornou uma resposta inválida. |
| `not_run` | O fluxo parou antes de chegar ao módulo. |

Se um módulo falhar, a revisão fica incompleta e o comando termina com código 2.
Os candidatos dos módulos concluídos ficam na auditoria. O kit não gera
`ai_review` parcial. Para avaliar o resultado, confira também o estado da revisão
inteira, pois o Judge pode falhar depois da geração dos candidatos.

O [histórico local](historico.md#módulos-de-revisão) mostra execuções,
dispensas, falhas, candidatos, confirmações, duplicatas e consumo por módulo.

## Como adicionar um módulo ao kit

O [registro](../gates/quality_gates/reviewers/__init__.py) contém definições
estáticas distribuídas no wheel. O [generalista](../gates/quality_gates/reviewers/general.py),
o [especialista de lógica](../gates/quality_gates/reviewers/logic.py),
a [função comum dos oito novos módulos](../gates/quality_gates/reviewers/specialist.py)
e os [perfis sintéticos dos testes](../gates/tests/test_reviewers.py) exemplificam
o [contrato](../gates/quality_gates/reviewers/contract.py).

1. Crie um arquivo no pacote `quality_gates.reviewers` com uma instância de
   `Reviewer`. Escolha um ID único e estável, escreva a responsabilidade e as
   instruções e restrinja `categories` aos tipos que o módulo sabe produzir.
2. Declare em `inputs` quais campos opcionais o módulo pode receber entre
   `spec` e `gates`. Use `requires` para exigir um subconjunto desses campos.
   `ReviewInput` fornece sempre `previous`, `NEW` e `added_lines` ao provedor.
   Sem acesso a `gates`, o módulo precisa deixar `gate_rule` vazio.
3. Registre a instância na tupla `Registry(specialists=...)`. Preserve a ordem
   de execução. Em empates de gravidade o filtro exato mantém a primeira
   ocorrência. A versão de cada módulo é calculada a partir das instruções,
   esquema de resposta, entradas opcionais e requisitos.
4. Valide o retorno estruturado com `check` e `findings`. Cada achado contém
   `file`, `line`, `evidence`, `severity`, `kind` e `gate_rule`. O contrato
   gera `ReviewResult` com os achados validados e os dados necessários para a
   comparação exata antes do mascaramento. Esses dados brutos ficam em memória.
5. Inclua testes de ativação, dispensa, falha, entradas mínimas, casos positivos
   e negativos, repetição entre revisores, histórico e custos. Atualize o teste
   do catálogo, avalie o prompt e meça o ganho sobre o generalista antes de
   recomendar a adoção do módulo.

Para testar a integração local sem provedores, rode na raiz do kit com o pacote instalado.

```bash
python -m pytest -q gates/tests/test_reviewers.py gates/tests/test_cross_review.py gates/tests/test_semantic_dedup.py
```
