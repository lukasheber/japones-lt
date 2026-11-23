---
name: revisar-curso
description: Revisa a coerência do curso de japonês com o agente revisor-de-curso (uma lição no contexto das anteriores, um bloco ou o curso inteiro) e apresenta o relatório. Use com o alvo, ex.: /revisar-curso 02, /revisar-curso b01, /revisar-curso curso.
---

# Revisar a coerência do curso

Argumento: o alvo. Um número (`02`) revisa essa lição no contexto das anteriores; `bNN` revisa um bloco; `curso` revisa tudo o que existe. Sem argumento: a lição mais recente em `roteiro/`.

1. Lance o agente `revisor-de-curso` com a tarefa: "Revise <alvo> seguindo o seu roteiro." Ele roda o validador e o registro, julga o que a máquina não vê e escreve `roteiro/revisoes/<alvo>-<data>.md`.
2. Leia o relatório. Confira por amostragem dois ou três itens nos arquivos citados: se algum estiver errado (passo inexistente, citação que não bate), diga isso ao aluno.
3. Apresente ao aluno: o caminho do relatório, os itens que bloqueiam e os mais importantes a corrigir, e o que vai para o nativo. Pergunte se é para aplicar as correções; se sim, faça as mudanças (ou relance o `criador-de-licao` para reescrever a lição, subindo o `version`) e rode o validador de novo.
