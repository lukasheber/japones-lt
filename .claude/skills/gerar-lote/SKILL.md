---
name: gerar-lote
description: Gera várias lições do curso de japonês em sequência, cada uma criada, validada, revisada e corrigida automaticamente (até 2 rodadas), e entrega um relatório do lote para o aluno aprovar. Use com a faixa de lições, ex.: /gerar-lote 03-10.
---

# Gerar um lote de lições

Argumento: a faixa (`03-10`). As lições saem **em ordem e uma de cada vez**: cada uma depende da anterior (o briefing lê a lição anterior e o registro do curso).

## Antes de começar

- Todas as lições da faixa precisam estar no `roteiro/plano.yaml`. Se alguma não estiver, pare: o bloco precisa ser planejado (`/planejar-bloco`) e o plano aprovado pelo aluno antes.
- Lição da faixa que já tem arquivo: não recrie; só revise e corrija (pule o passo 1 do ciclo).
- Comece o relatório do lote em `roteiro/lotes/<AAAA-MM-DD>-<faixa>.md`.

## Ciclo de cada lição

1. **Criar:** lance o `criador-de-licao` com "Escreva a lição NN seguindo o seu passo a passo."
2. **Validar:** `python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml`.
3. **Revisar e corrigir:** siga o ciclo do `/corrigir-licao` (revisor → corretor → validador → revisor, até 2 rodadas de correção).
4. **Decidir:**
   - sem item que bloqueia (fora os `[humano]`): anote no relatório do lote e siga para a próxima lição;
   - com item que bloqueia depois de 2 rodadas, ou erro de validação: **pare o lote** (as próximas lições dependeriam de uma lição quebrada), anote e apresente ao aluno.
5. Anote no relatório do lote, por lição: versão final, rodadas, itens aplicados, o que sobrou (`[humano]`, `[plano]`, nativo), mudanças no `plano.yaml`, caminho dos relatórios de revisão.

## No fim do lote

1. Revise o bloco inteiro uma vez: lance o `revisor-de-curso` com "Revise o bloco bNN seguindo o seu roteiro." quando o lote fechar um bloco (ou "Revise <faixa>..." senão), e acrescente os pontos dele ao relatório do lote.
2. Apresente ao aluno: as lições prontas, a lição em que o lote parou (se parou), a lista única dos itens `[humano]`, as perguntas para o nativo de todas as lições e o caminho do relatório do lote.
3. Não gere áudio e não faça commit sem o aluno aprovar. Depois da aprovação: `python app/tools/audio.py gerar` (cota de 100 requisições/dia por modelo de TTS: umas 12 por lição) e commit.
