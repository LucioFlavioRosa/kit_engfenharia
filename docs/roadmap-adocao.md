# Etapas 20 a 25 — adoção e uso diário

A [primeira parte do roadmap](roadmap.md) chegou à candidata 2.0.0rc1.
A 2.0.0rc2 concentra a preparação dos projetos, os testes por impacto e
a manutenção dos agentes. O [guia de primeiro uso](inicio-rapido.md) descreve
os comandos da versão estável 2.0.0. Os gates completos e as versões fixas dos consumidores foram preservados.

| Feito | Etapa | Entrega | Verificação |
|---|---|---|---|
| [x] | 20 | `quality-gates init` | Detecta o módulo, prevê as escritas e prepara configuração, agentes e integrações opcionais. Não substitui arquivos locais sem uma escolha explícita. |
| [x] | 21 | `quality-gates doctor` | Valida ambiente, dependências do Python ativo, base, diretórios, arquitetura declarada e presença das integrações. Oferece JSON para automação. |
| [x] | 22 | Perfis de uso | Essencial, Recomendado e Completo independem do módulo de linguagem. O cliente padrão prepara ambos os agentes. |
| [x] | 23 | `quality-gates quick` | Distingue documentação, testes impactados e execução completa. O CI e alterações críticas mantêm a suíte completa. |
| [x] | 24 | `quality-gates update` | Sincroniza recursos da versão instalada ou instala um wheel local compatível. Detecta divergências e preserva personalizações. |
| [x] | 25 | `quality-gates review` | Mesma entrada para Claude Code e Codex, prévia sem IA e execução explícita. Reutiliza a seleção, o Judge e o histórico. |

## Critérios para promover a candidata

- [Instalação a partir do wheel](../gates/tests/ci_adoption.py) em diretório
  temporário fora do checkout. Verificar a repetição sem alterações, licenças,
  atualização e calibração offline. O CI executa este cenário nas duas versões
  Python da matriz de empacotamento.
- Instalação e reversão em ambiente virtual de teste. Verificar a política e
  as skills locais antes e depois. Preservar configurações existentes de CI.
- Conferir a seleção rápida com testes que passam e falham, sem usar essa
  execução como comprovante de todos os gates.
- Confirmar a versão do pacote, a origem dos recursos e a Action no
  [CI do kit](../.github/workflows/kit-ci.yml). A igualdade inclui exemplos,
  fontes de skills, avaliações e referências distribuídas no wheel.
- Acompanhar PR e main. Validar o percurso completo com as identidades e
  integrações permitidas na organização antes de recomendar adoção ampla.

## Limites

O recurso de calibração embutido reproduz dados históricos do kit. O uso
real depende do feedback dos projetos. O diagnóstico não executa testes nem
consulta credenciais. Claude Code autenticado, resumo remoto no GitHub e no
Azure e adoção em ambientes privados continuam com validações pendentes.
A instalação de ferramentas de revisão não concede autorização para compartilhar
código. [Publicação e promoção de tags](contribuir.md#lançar-uma-versão-do-kit)
são decisões separadas.
