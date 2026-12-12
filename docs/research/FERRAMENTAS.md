# Ferramentas de engenharia reversa: estado e uso

[Pendências](PENDENCIAS-ENGENHARIA-REVERSA.md) · [Pesquisa](../../research/README.md) · [Arquitetura](../ARQUITETURA.md)

Ghidra e REA são ferramentas de pesquisa do agente de engenharia reversa. O produto não depende delas, não as distribui e não as executa. Pseudocódigo descompilado é uma reconstrução aproximada: toda hipótese que chega ao motor precisa de um teste independente neste repositório. Código-fonte oficial tem prioridade quando existe.

## Conferência em 12/12/2026, máquina do proprietário (Windows 11, i5-13450HX)

| Item | Estado | Como foi conferido |
|---|---|---|
| Ghidra 12.2 (`ghidra_12.2_PUBLIC`) | **Disponível** | `check_ghidra.py`: versão 12.2, revisão `8ca90770…3e9a`, `analyzeHeadless.bat` e descompilador x64 presentes |
| JDK 25 | **Disponível** | Temurin 25.0.5.1, dentro da faixa declarada pelo Ghidra |
| Evidência REA de validação | **Confere** | `cor.exe` do laboratório `ghidra-check-20261212` (SHA-256 `dbf642cb…97e1`) casa com o registro `ev_331b3f03…e115` de `rea-evidence.json` |
| Skills `ghidra-static-analysis` e `reverse-engineer-anything` | Presentes | Arquivos `SKILL.md` encontrados |
| Laboratórios `rea-lab`, `cor-daylight`, `kdenlive-26.08.3` | Presentes | Pastas encontradas em `H:\PROJETOS\rea-lab` |
| CLI `rea` | **Não localizada** nesta sessão | Fora do PATH do PowerShell usado pelo agente executor. Registrado como indisponível para o executor, sem impacto no produto |
| Distribuição Kdenlive 26.08.3 verificada | **Disponível** em `L:\vangogh-lab` | SHA-256 do instalador igual ao `.sha256` oficial do KDE; usada para P0 |

O agente executor não rodou análise no Ghidra. Os ensaios desta rodada usaram só ferramentas de linha de comando abertas (FFmpeg, melt) e código próprio.

## Quando pedir uma análise

Quando um comportamento medido não tem explicação no código-fonte público ou o produto estudado não tem fonte. Registrar o pedido em [PENDENCIAS-ENGENHARIA-REVERSA.md](PENDENCIAS-ENGENHARIA-REVERSA.md) com a pergunta, a evidência, o impacto e a prioridade. Continuar o trabalho independente enquanto isso.
