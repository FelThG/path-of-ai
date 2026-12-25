# PathOfAI (`poe2-build-architect`) — Alpha 2 (`v0.2.0-alpha.2`)

**AI Build Architect para Path of Exile 2 (1.0)** — integra um único servidor MCP (`pob2-architect`, 22 ferramentas) diretamente ao motor oficial em LuaJIT do **Path of Building Community (PoE2)** instalado no seu PC, combinando diagnóstico 1-call com **-86,9% menos tokens**, **versionamento automático de builds (`v1 → v2 → ...`)**, simulação real de árvore passiva com **diff clicável**, importação do `poe.ninja`, compras curadas na **Trade2** fisicamente validadas dentro do PoB2, cálculo de probabilidades de **Crafting**, sincronização **Multi-Abas** no seu PoB2 aberto e geração de **Relatórios Visuais estilo PoE Ninja** (100% autocontidos, com `<canvas>` interativo da árvore `1.0`).

---

## Pré-requisitos (Windows)

1. **Path of Building Community (PoE2)** instalado e aberto pelo menos uma vez (padrão em `%APPDATA%\Path of Building Community (PoE2)`):
   - Download oficial: https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases
2. **Python 3.11 ou 3.12+** instalado com `Add Python to PATH`.
3. **Git** instalado.

---

## Instalação em 1 Comando (Pronto para Usar)

Abra o **PowerShell** e rode:

```powershell
git clone https://github.com/FelThG/path-of-ai.git
cd path-of-ai
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### O que o `install.ps1` faz automaticamente:
1. Detecta seu **Path of Building (PoE2)** instalado (`lua51.dll` e sprites `TreeData/1_0`).
2. Cria um ambiente virtual isolado (`pob2-architect\.venv`) e instala `Pillow` + `poe2brain`.
3. Indexa o banco local `poe2.db` diretamente a partir dos dados atualizados do seu PoB2.
4. Instala globalmente a skill **`/poe2-build-architect`** e registra o servidor MCP **`pob2-architect`** em `~/.gemini/config/mcp_config.json` (preservando outros MCPs que você já tenha).
5. Roda `test_smoke.py` para validar todas as **22 ferramentas** antes de finalizar.

*(Caso seu PoB2 esteja instalado em outra pasta, passe `-Pob2Dir "D:\Caminho\Path of Building Community (PoE2)"`).*

---

## Como Usar no Antigravity

Depois de rodar o `install.ps1`, basta chamar `/poe2-build-architect` (ou pedir em português natural em qualquer pasta/conversa):

- **Analisar build local ou do PoE Ninja + Gerar Dashboard Visual estilo PoE Ninja:**
  > `/poe2-build-architect Analise minha build no PoB2 (ou o link https://poe.ninja/poe2/...), cheque meu Spirit real e gere o relatório visual completo.`
- **Plano de Evolução com Orçamento em Divines (Trade2 + Buy vs Craft):**
  > `/poe2-build-architect Usando até 2 Divines, me mostre o que ajustar nos meus itens atuais e quais compras reais fazer na Trade2 sem destampar resistências nem mexer nos meus Uniques core.`
- **Otimizar Árvore Passiva & Comparar em Abas dentro do PoB2:**
  > `/poe2-build-architect Audite os pontos mais fracos da minha árvore, monte uma variante melhorada e salve um Workspace multi-abas para eu comparar no dropdown do meu PoB2 aberto.`

---

## Principais Recursos

- **Zero Alucinação (LuaJIT Headless PoB2 1.0):** Todos os cálculos de DPS, EHP, Max Hit, Spirit, Mana/ES Sustain e requisitos de atributos rodam dentro do motor oficial do seu PoB2.
- **Auto-Auditoria das 9 Quests Permanentes de Campanha & Dewater Pinnacle:** Corrige automaticamente exports do `poe.ninja` que vêm com as quests de `+100 Spirit` e resistências desmarcadas no `<Config>`, e separa DPS inflado de *PoB-warrior* do DPS sustentável em Pinnacle Boss.
- **Trava Física Real nas Sugestões da Trade2:** Nenhum item entra nas recomendações sem antes ser equipado dentro do PoB2 — bloqueia automaticamente offhands incompatíveis com armas de 2 mãos (ex.: *Focus* com *Talisman* 2H), valida `Str/Dex/Int`, protege seus *Uniques* habilitadores e garante `75/75/75%` de resistências elementais.
- **Sincronização Multi-Abas (`Builds\AI_Drafts\<Build>_AI_Workspace.xml`):** Nunca sobrescreve sua build original; cria um único XML com a aba `Original` intacta ao lado das abas `IA - Tree` e `IA - Upgrades` selecionáveis direto no dropdown do PoB2.
- **Relatório HTML Autocontido Fiel ao PoE Ninja:**
  - Ícones 2D oficiais resolvidos e cacheados automaticamente (`icon_resolver.py` recorta retratos de **todas as Ascendências** e medalhões de **Keystones/Notables** direto do `TreeData/1_0` do PoB2, e faz cache local permanente das artes 2D de itens/uniques/charms/frascos).
  - `<canvas>` interativo da **Passive Tree 1.0** (`4.933` nós) com zoom/pan, tooltips, **abas sincronizadas direto na árvore**, botão **Focar Alterações**, halos nos nós e **lista clicável de nós adicionados/removidos** com stats exatos (`Dourado` = atual, `Verde` = adicionado pela IA, `Vermelho` = removido).
  - **Versionamento & Histórico de Evolução (`Builds\AI_Drafts\.history\`):** cada nova revisão salva no PoB2 gera automaticamente `v1 → v2 → ...` com *fresh reload* do disco (nunca reusa estado sujo em memória) e registra o diff exato de nós, itens e métricas entre versões.
  - Plano de Evolução em **3 etapas inteligíveis**: *1. Ajustes no Gear Atual (Qualidade/Runas/Anoint)*, *2. Compras Reais Lado a Lado (`Sai` → `Entra` → `Resultado no PoB2`)* e *3. Veredito Matemático Comprar vs Craftar*.

---

## Mapa das 22 Ferramentas do MCP (`pob2-architect`)

| Categoria | Ferramentas MCP |
| :--- | :--- |
| **Diagnóstico 1-Call & Sync Multi-Abas** | `pob2_analyze_build`, `pob2_list_builds`, `pob2_load_build`, `poe2_ninja_import`, `pob2_save_workspace_draft` |
| **Auditoria & Skills** | `pob2_audit_build`, `pob2_skill_report` |
| **Árvore Passiva & Anoints** | `pob2_audit_allocated_nodes`, `pob2_search_tree`, `pob2_simulate_tree`, `pob2_scan_anoints` |
| **Testes de Itens & Uniques** | `pob2_evaluate_item`, `pob2_list_uniques`, `pob2_test_custom_mods` |
| **Economia & Trade2 Verificada** | `poe2_get_leagues`, `poe2_economy_overview`, `poe2_curated_upgrades` |
| **Crafting, Mecânicas & Relatório** | `poe2_craft_odds_plan`, `pob2_query_craft_data`, `poe2_mechanics_knowledge`, `poe2_synergy_pack`, `pob2_render_report` |

---

## Créditos & Licenças

Consulte [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) para detalhes completos das licenças de terceiros (*Path of Building Community PoE2*, *Guia do Exilado* e *poe2brain*).
