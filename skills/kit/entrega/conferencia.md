# Conferir o plano e o resultado

Duas conferências, as duas só de leitura: uma **antes do "Aprovar"** (passo 3 da `entrega`) e outra
**depois da última revisão** (passo 7).

## Antes do "Aprovar"

Releia o plano e confira os itens abaixo. Escreva o resultado numa seção **Conferência** do plano,
uma linha por item, com "sem conflito" quando não achar nada.

- **(a) Critérios.** Cada critério de aceite tem, no plano, um teste ou outra verificação. Os
  critérios são os da especificação ou, quando ela não os traz, os que o próprio plano escreveu
  (passo 3). O que só se verifica com dado real, no CI ou pela pessoa fica marcado assim, com quem
  verifica. Se a especificação numera os critérios (`CA-01`, `RF-3`), rode `criterios.py`, abaixo.
- **(b) Decisões.** Nada no plano contradiz uma decisão já tomada (pendência respondida, registro de
  decisão, texto do pedido) nem a especificação. Quando dois documentos discordam, o plano diz qual
  vale e por quê.
- **(c) Convenções.** O plano segue as regras do `AGENTS.md` ou `CLAUDE.md` e os padrões do código
  vizinho: nomes e idioma, formato de erro e de código de retorno, de onde vem o autor de uma ação,
  saneamento de nome de arquivo e de texto de usuário.
- **(d) Termos.** O mesmo conceito não aparece com dois nomes no plano, no código ou na API, nem dois
  conceitos com o mesmo nome (esquema ou tipo com nome repetido, por exemplo).

Sem decisões registradas nem especificação, escreva "não se aplica" em (b). O item (a) vale sempre,
porque o plano escreve os critérios que o pedido não traz.

**Gravidade.** O que conflita com decisão tomada ou com regra obrigatória do `AGENTS.md` ou
`CLAUDE.md` (as que dizem "sempre", "nunca" ou "obrigatório") **bloqueia** o "Aprovar": corrija o
plano ou pergunte antes de pedir a aprovação. O resto é **aviso**: fica na *Conferência* e aparece na
tela da aprovação.

### `criterios.py`

```
python <pasta desta skill>/criterios.py <especificação>... --testes <pasta>... [--padrao REGEX]
```

Lista os critérios da especificação que nenhum arquivo sob `--testes` cita. O padrão é `CA-<número>`;
`--padrao` troca a expressão. Só procura a string: critério sem citação não quer dizer sem
verificação (o CI inteiro verifica "os testes antigos continuam passando"), e citação não prova que o
teste o confere. Use a lista para marcar cada critério no plano. Sai com 0 depois de listar e com 2
se não leu os arquivos ou se a especificação não tem nenhum critério pelo padrão. Em projeto com
back e front, passe as pastas de teste dos dois.

## Depois da última revisão

Antes do relatório, compare o resultado com o plano aprovado: cada item do plano e cada critério
citado fica **feito**, **feito diferente** (com o motivo) ou **não feito**. O que ficou diferente ou
não feito vai para o relatório e, se muda a regra aprovada, para o passo 6. Na `rodada`, quem faz
isto é a Convergência (passo 5), contra as referências da tarefa: não repita.

Quando os critérios são os do plano, use o plano como especificação para ver quais nenhum teste cita:

```
python <pasta desta skill>/criterios.py "$(git rev-parse --git-path entrega-plano.md)" --testes <pasta>...
```
