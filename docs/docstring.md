# Padrão de docstring

Para que serve: o texto do docstring é o que a busca do CodeGraph enxerga
([antes da escrita](antes-da-escrita.md)). Um docstring bom faz a função ser achada por quem
não sabe o nome, e o agente reaproveita em vez de reescrever. Um docstring verboso faz o
contrário: vira ruído para quem lê e acerta busca que não tem nada a ver.

A regra cabe em uma frase: **uma linha que diz o que o código faz, com os termos do negócio
e uns poucos sinônimos; depois, só o que o tipo e o nome não dizem; e nenhuma história.**

## A estrutura

```python
def conferir_prazo(contrato: Contrato, hoje: date, tolerancia_dias: int = 0) -> bool:
    """Confere se o contrato venceu (validar vencimento, checar expiração, prazo esgotado).

    O dia do vencimento ainda conta como vigente, por regra do jurídico.

    Args:
        contrato: usa a data de fim do contrato original, não a do aditivo.
        hoje: data de referência, em horário de Brasília.
        tolerancia_dias: dias de carência após o fim; 0 desliga a carência.

    Returns:
        True se o prazo (mais a tolerância) já passou.

    Raises:
        ContratoSemDataError: se o contrato não tem data de fim.
    """
```

Cinco partes, da primeira à última, e só a primeira é obrigatória:

| Parte | Obrigatória? | O que vai nela |
|---|---|---|
| Linha de busca | Sim | O que o código faz e, entre parênteses, 3 a 5 sinônimos |
| Parágrafo | Não | Regra, unidade ou armadilha que o código não mostra |
| `Args:` | Só se algum parâmetro tem regra | Uma linha por parâmetro: o que significa |
| `Returns:` | Só se o retorno tem significado além do tipo | Uma linha: o que o valor quer dizer |
| `Raises:` | Só para o que quem chama precisa tratar | A exceção e quando ocorre |

## As regras

1. **Linha de busca: uma linha, até uns 100 caracteres, com verbo no presente.**
   "Valida...", "Calcula...", "Devolve...", "Cria...". Diz **o que** faz, não **como**.
2. **Sinônimos entre parênteses, no fim da linha: de 3 a 5.** Os termos que alguém usaria
   para procurar essa função e que o nome não traz. Mais que isso vira lista de
   palavras-chave.
3. **Termos do negócio, no idioma em que a equipe busca.** A busca é por palavras e não
   atravessa idioma: uma consulta em inglês não acha docstring em português. Se o código
   mistura os dois, ponha o termo nos dois entre os sinônimos.
4. **Parágrafo, curto e opcional.** Só para o que o nome e o tipo não mostram: unidade ("em
   centavos"), regra de arredondamento, efeito colateral ("grava no banco", "envia
   e-mail"), armadilha. Sem número fixo de linhas, mas se passa de uns 4 ou 5, o assunto
   provavelmente é uma decisão e pertence ao [histórico](#onde-fica-o-histórico).
5. **`Args`: uma linha por parâmetro, dizendo o que ele significa.** Unidade, formato, regra,
   valor especial (`None` quer dizer sem limite). Não repita o nome nem o tipo. Parâmetro
   sem nada a acrescentar fica de fora, e `self` e `cls` nunca entram.
6. **`Returns`: uma linha dizendo o que o valor quer dizer**, não o tipo. Função que não
   devolve nada não tem `Returns`.
7. **`Raises`: só as exceções que a função lança por regra e que quem chama precisa
   tratar.** Não liste as que vêm de fora, como erro de rede ou de banco.
8. **Teste de cada linha:** se ela só repete o nome ou o tipo, apague. Função trivial fica
   só com a linha de busca.
9. **Não escreva:**
   - o nome da função ou da classe de novo ("Função conferir_prazo");
   - "esta função...", "este método...";
   - **histórico ou decisão**: "antes fazia...", "foi movida na refatoração", "escolhemos X
     porque...", versão, data, nome de quem pediu, `TODO`. Ver abaixo.
10. **Classe:** uma linha com o que ela representa ou de que cuida; atributos com regra
    entram em `Attributes:`. Método que só dá acesso a um campo leva a linha, curta.
11. **Linguagem sem docstring (TypeScript, JavaScript):** um comentário `/** ... */`
    **imediatamente acima** da declaração, com a mesma estrutura (`@param`, `@returns` no
    lugar de `Args`, `Returns`). Comentário dentro do corpo ou no fim da linha não é
    indexado.

## Onde fica o histórico

O docstring descreve o que o código **faz hoje**. Ele não conta como chegou até aqui: o
código muda, o docstring de história não é atualizado por ninguém e passa a mentir.

Evolução e decisão vão para um documento à parte, **`docs/historico.md`**, uma entrada nova no
topo, objetiva, de 1 a 3 linhas:

```
AAAA-MM-DD | área | o que mudou | por quê | PR ou commit
```

Exemplo:

```
2026-12-02 | contratos | Prazo passou a vir do contrato original | O aditivo não muda o prazo legal | #212
2026-11-20 | boletos | Multa movida para o módulo de cobrança | Duplicava a regra de juros | #198
```

O que entra: decisão que alguém vai querer entender depois (por que um caminho foi escolhido
e outro descartado), o que foi movido ou removido, mudança de regra de negócio. O que não
entra: o que o `git log` já conta sozinho (correção de erro de digitação, ajuste de
formatação). Se o projeto já tem um `CHANGELOG`, use-o no lugar. Um modelo pronto está em
[`examples/historico.md`](../examples/historico.md).

O bloco do `AGENTS.md` pede ao agente exatamente isso: ao fazer uma mudança que valha ser
lembrada, registrar no histórico, e não no docstring nem em comentário.

## Exemplos

Bom, função simples (só a linha de busca):

```python
def buscar_cliente_por_cnpj(cnpj: str) -> Cliente | None:
    """Busca o cliente pelo CNPJ (localizar empresa, consultar cadastro, obter cliente)."""
```

Bom, com regra que o tipo não diz:

```python
def cobrar_multa(fatura: Fatura, dias_atraso: int) -> int:
    """Calcula e grava a multa por atraso (mora, juros, atraso).

    Args:
        dias_atraso: dias corridos após o vencimento; 0 não gera multa.

    Returns:
        Valor em centavos, arredondado para cima.
    """
```

Ruim, repete o nome e não diz nada:

```python
def conferir_prazo(data_limite: date, hoje: date) -> bool:
    """Função conferir_prazo."""
```

Ruim, `Args` e `Returns` que só repetem o que a assinatura já diz:

```python
def somar_itens(itens: list[Item]) -> Decimal:
    """Esta função recebe uma lista de itens do pedido e retorna a soma.

    Args:
        itens: a lista de itens do pedido.

    Returns:
        A soma dos valores dos itens, como Decimal.
    """
```

Melhor: `"""Soma o valor dos itens do pedido (total, subtotal)."""`

Ruim, conta história e decisão dentro do docstring:

```python
def conferir_prazo(contrato: Contrato, hoje: date) -> bool:
    """Confere se o contrato venceu.

    Historicamente essa verificação ficava no módulo de aditivos, mas foi movida para cá
    na refatoração de março porque havia duplicação. Optamos por usar a data do contrato
    original depois de uma discussão com o jurídico (ver ticket 4521).
    """
```

Melhor: o docstring fica com `"""Confere se o contrato venceu (validar vencimento, checar expiração)."""`,
e a história vira uma linha em `docs/historico.md`.

TypeScript:

```ts
/**
 * Converte o valor para moeda local (formatar, preço, reais).
 * @param valor em centavos.
 * @returns texto como "R$ 12,50".
 */
export const formatarMoeda = (valor: number) => ...
```

## O que a busca indexa (medido)

Medido com o CodeGraph 1.6.7 em projetos pequenos de teste, em Python e em TypeScript:

| Onde está o texto | A busca acha? |
|---|---|
| Docstring de função, método e classe | Sim |
| Docstring do módulo (topo do arquivo) | Sim, no arquivo |
| Comentário imediatamente acima da função (`#`, `//` ou `/** */`) | Sim, mesmo vários seguidos |
| Comentário acima, separado da função por uma linha em branco | Sim |
| Comentário **dentro do corpo** da função | **Não** |
| Comentário **no fim da linha** do `def` | **Não** |
| Docstring de 400 ou de 3.000 palavras | Sim, inteiro: não há corte |
| Palavra por prefixo (`valid` acha "valida") | Sim |
| Radical e sinônimo (`validar` não acha "valida"; `expiracao` não acha "vencimento") | **Não** |
| Consulta em inglês sobre docstring em português | **Não** |

Duas consequências das regras acima:

- Por isso o texto que importa fica no docstring ou no comentário **acima**; o que se escreve
  dentro do corpo serve para quem lê o código, não para a busca.
- Sem docstring, palavras que não estão no nome ficam invisíveis: no código real do
  `back-reputacional`, uma função sem docstring não foi achada por 3 consultas com palavras
  que só estariam nele (0 de 3) e passou a ser achada por todas (3 de 3) depois do docstring
  ([medição](antes-da-escrita.md#como-buscar-codegraph_search-com-3-palavras)).
- O índice não corta docstring comprida, então a brevidade não é limite do CodeGraph. Ela é
  por precisão: quanto mais palavras, mais buscas sem relação acham a função, e mais o
  leitor tem de ler antes de entender. Por isso `Args` e `Returns` entram, mas só com o que
  o tipo não diz; e por isso o histórico fica fora: ele traz palavras de outros assuntos.

## Como o kit usa este padrão

- O bloco que o comando [`anti-duplicacao`](antes-da-escrita.md) escreve no `AGENTS.md`
  traz uma versão compacta destas regras (a estrutura, a proibição de histórico e a regra
  de registrar a evolução em `docs/historico.md`), para o agente seguir ao escrever, e um
  item para conferir os docstrings novos ao revisar.
- O gate `docstring` ([módulo Python](modulo-python.md#docstring-opcional)) confere só que o
  docstring **existe**. Tamanho, sinônimos, `Args`/`Returns` e ausência de histórico
  dependem da regra do `AGENTS.md` e de quem revisa.
