# Padrão de docstring

Para que serve: o texto do docstring é o que a busca do CodeGraph enxerga
([antes da escrita](antes-da-escrita.md)). Um docstring bom faz a função ser achada por quem
não sabe o nome, e o agente reaproveita em vez de reescrever. Um docstring verboso faz o
contrário: vira ruído para quem lê e acerta busca que não tem nada a ver.

A regra cabe em uma frase: **uma linha que diz o que o código faz, com os termos do negócio
e uns poucos sinônimos.**

## As regras

1. **Uma linha, até uns 100 caracteres, com verbo no presente.** "Valida...", "Calcula...",
   "Devolve...", "Cria...". Diz **o que** faz, não **como**.
2. **Sinônimos entre parênteses, no fim: de 3 a 5.** Os termos que alguém usaria para
   procurar essa função, e que o nome não traz. Mais que isso vira lista de palavras-chave.
3. **Termos do negócio, no idioma em que a equipe busca.** A busca é por palavras e não
   atravessa idioma: uma consulta em inglês não acha docstring em português. Se o código
   mistura os dois, ponha o termo nos dois entre os sinônimos.
4. **Mais linhas só para o que o nome e o tipo não mostram:** unidade ("em centavos"), regra
   de arredondamento, efeito colateral ("grava no banco", "envia e-mail"), exceção que a
   função lança por regra. Duas ou três linhas no total, no máximo.
5. **Não escreva:**
   - o nome da função ou da classe de novo ("Função conferir_prazo");
   - o tipo ou a assinatura, que já estão no código;
   - seções `Args`, `Returns`, `Raises` do que é óbvio. Só a linha de um parâmetro que tem
     unidade, formato ou regra que o nome não mostra;
   - "esta função...", "este método...";
   - histórico ("antes fazia...") e `TODO`. Isso vai no commit ou no pull request;
   - justificativa longa. Se a decisão precisa de explicação, vai em um comentário no corpo
     da função, perto da linha a que se refere.
6. **Classe:** uma linha com o que ela representa ou de que cuida. Método que segue o
   padrão óbvio (um acesso a um campo) também leva a linha, curta.
7. **Linguagem sem docstring (TypeScript, JavaScript):** um comentário `/** ... */` ou `//`
   **imediatamente acima** da declaração, com a mesma regra. Comentário dentro do corpo ou no
   fim da linha não é indexado.

## Exemplos

Bom (uma linha, com sinônimos):

```python
def conferir_prazo(data_limite: date, hoje: date) -> bool:
    """Valida o vencimento do boleto (prazo, data limite, expiração)."""
```

Bom (duas linhas, porque há unidade e efeito colateral que o nome não mostra):

```python
def cobrar_multa(fatura: Fatura) -> int:
    """Calcula e grava a multa por atraso (mora, juros, atraso).

    Valor em centavos, arredondado para cima.
    """
```

Ruim, repete o nome e não diz nada:

```python
def conferir_prazo(data_limite: date, hoje: date) -> bool:
    """Função conferir_prazo."""
```

Ruim, verboso: descreve o que a assinatura já diz, em uma seção que ninguém lê.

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

TypeScript:

```ts
/** Converte o valor para moeda local (formatar, preço, reais). */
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
  leitor tem de ler antes de entender.

## Como o kit usa este padrão

- O bloco que o comando [`anti-duplicacao`](antes-da-escrita.md) escreve no `AGENTS.md`
  traz uma versão compacta destas regras, para o agente seguir ao escrever, e um item para
  conferir os docstrings novos ao revisar.
- O gate `docstring` ([módulo Python](modulo-python.md#docstring-opcional)) confere só que o
  docstring **existe**. Tamanho, sinônimos e clareza dependem da regra do `AGENTS.md` e de
  quem revisa.
