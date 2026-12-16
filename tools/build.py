#!/usr/bin/env python3
"""Gera as versões portáteis da skill a partir de SKILL.md + references/.

A skill mora em `skills/portugues-tecnico-controlado/`, o layout que Claude Code,
Codex, Hermes e OpenClaw aceitam como plugin. Ela é escrita para agentes com
skills: frontmatter YAML e `references/` carregadas sob demanda por caminho
relativo. Fora dali nada disso existe, então o bundle achatado precisa de dois
consertos — tirar o frontmatter e reescrever os caminhos que apontariam para
arquivos ausentes.

  python3 tools/build.py              escreve dist/ e docs/index.html
  python3 tools/build.py --verificar  não escreve; exit 1 se algo estiver defasado

O `--verificar` roda no init.sh antes dos casos: é grátis, não chama a API, e é
o que impede dist/ e docs/ de divergirem do prompt sem ninguém notar.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = "skills/portugues-tecnico-controlado"
ORIGEM = "https://github.com/kayquer/portugues-tecnico-controlado"

# Seções que o compacto corta. Se uma delas sumir do SKILL.md, o build morre em
# vez de emitir um bundle silenciosamente truncado — renomear um H2 passa a ser
# um erro visível.
CORTA_NO_COMPACTO = ("Requisitos", "Limites", "Problemas comuns", "Referências")
# O texto completo das regras mora em references/ desde a v1.3, para o SKILL.md
# caber no limite de leitura do OpenClaw. O compacto continua levando as regras
# inteiras (sem os exemplos), como levava quando elas estavam no SKILL.md.
REGRAS_NO_COMPACTO = ("regras-desambiguacao.md", "regras-consistencia.md")
# Do léxico o compacto leva as duas tabelas que substituem o dicionário da ASD,
# mais as siglas: a PTC-6 manda aplicar o glossário de siglas por nome, e sem a
# seção o compacto prometeria uma coisa que não está nele.
MANTEM_DO_LEXICO = ("Evite → use", "Conectores ambíguos", "Siglas")

NOTA_PACOTE = (
    "Este arquivo é o pacote completo. Onde o texto mandar consultar outra seção, "
    "ela já está aqui embaixo — não há arquivo externo para carregar."
)


def erro(msg):
    sys.exit(f"erro: {msg}")


def le(caminho):
    p = REPO / caminho
    if not p.exists():
        erro(f"arquivo não encontrado: {caminho}")
    return p.read_text(encoding="utf-8")


def frontmatter(texto):
    """Separa o frontmatter YAML do corpo. Devolve (campos, corpo)."""
    if not texto.startswith("---\n"):
        erro("SKILL.md não começa com frontmatter YAML")
    _, bruto, corpo = texto.split("---\n", 2)
    campos = dict(re.findall(r"^(\w+):\s*(.+)$", bruto, re.MULTILINE))
    return campos, corpo.lstrip("\n")


def secoes(texto):
    """Fatia um markdown em [(titulo_h2 ou None, bloco)], preservando a ordem."""
    partes = re.split(r"^(## .+)$", texto, flags=re.MULTILINE)
    saida = [(None, partes[0])]
    for titulo, corpo in zip(partes[1::2], partes[2::2]):
        saida.append((titulo[3:].strip(), titulo + corpo))
    return saida


FORA_DO_COMPACTO = "a versão completa desta skill"


def reescreve_caminhos(texto, refs, presentes):
    """Troca `references/X.md` pelo que existe de fato no bundle.

    Reference que entrou vira o título da seção dela. Reference que ficou de
    fora — no compacto, ortografia e inglês ficam — aponta para a versão
    completa. Mandar para uma seção ausente seria pior que o caminho quebrado.
    """
    for r in refs:
        alvo = f"references/{r['arquivo']}"
        destino = f'a seção "{r["titulo"]}"' if r["arquivo"] in presentes else FORA_DO_COMPACTO
        for forma in (f"`{alvo}`", alvo, f"`{r['arquivo']}`"):
            texto = texto.replace(forma, destino)
    # O destino começa com artigo, e o caminho substituído vinha depois de
    # preposição: "estão em `references/x.md`" viraria "estão em a seção".
    # Numa skill de português controlado isso é a pior vitrine possível.
    texto = re.sub(r"\bem (a (?:seção|versão))", r"n\1", texto)
    texto = re.sub(r"\bde (a (?:seção|versão))", r"d\1", texto)
    return texto


def monta_completo(skill_corpo, refs):
    texto = "\n\n---\n\n".join([skill_corpo] + [r["texto"] for r in refs])
    for r in refs:
        if f"references/{r['arquivo']}" not in texto:
            erro(f"references/{r['arquivo']} não é citado em lugar nenhum — "
                 "o mapa de seções está errado")
    return reescreve_caminhos(texto, refs, {r["arquivo"] for r in refs})


# Exemplo didático: some no compacto. Nota normativa em blockquote (o `>` da
# PTC-6 sobre variante europeia) fica — é regra, não ilustração.
EXEMPLO = re.compile(r"^>.*[❌✅⚠️]")


def monta_compacto(skill_corpo, refs):
    blocos = []
    vistos = set()
    for titulo, bloco in secoes(skill_corpo):
        if titulo in CORTA_NO_COMPACTO:
            vistos.add(titulo)
            continue
        blocos.append(bloco)
    faltando = set(CORTA_NO_COMPACTO) - vistos
    if faltando:
        erro(f"seção que o compacto corta não existe mais no SKILL.md: {sorted(faltando)}")

    regras = []
    for arquivo in REGRAS_NO_COMPACTO:
        r = next((r for r in refs if r["arquivo"] == arquivo), None)
        if r is None:
            erro(f"references/{arquivo} sumiu — o compacto depende dele")
        regras.append(r["texto"].rstrip() + "\n\n")

    lexico = next((r for r in refs if r["arquivo"] == "lexico.md"), None)
    if lexico is None:
        erro("references/lexico.md sumiu — o compacto depende dele")
    tabelas, vistas = [], set()
    for titulo, bloco in secoes(lexico["texto"]):
        if titulo in MANTEM_DO_LEXICO:
            vistas.add(titulo)
            tabelas.append(bloco)
    faltando = set(MANTEM_DO_LEXICO) - vistas
    if faltando:
        erro(f"seção que o compacto mantém não existe mais no léxico: {sorted(faltando)}")

    texto = ("".join(blocos).rstrip() + "\n\n---\n\n" + "---\n\n".join(regras)
             + "---\n\n# " + lexico["titulo"] + "\n\n" + "".join(tabelas))
    texto = reescreve_caminhos(texto, refs, {"lexico.md", *REGRAS_NO_COMPACTO})
    texto = "\n".join(l for l in texto.splitlines() if not EXEMPLO.match(l))
    # Cada exemplo removido deixa o buraco dele. Sem isso o compacto sai com
    # três e quatro linhas em branco seguidas onde havia um bloco ❌/✅.
    return re.sub(r"\n{3,}", "\n\n", texto).rstrip() + "\n"


# A página de instalação mostra as 9 regras e o FAQ do README. Os dois moram
# só no README; a página os copia no build, para não haver duas versões que
# divergem na primeira edição feita à mão.
PAGINA = "https://kayquer.github.io/portugues-tecnico-controlado/"
TITULO_MAX, DESCRICAO_MAX = 60, 155


def secao_readme(readme, titulo):
    for t, bloco in secoes(readme):
        if t == titulo:
            return bloco
    erro(f'README.md sem a seção "## {titulo}" — a página depende dela')


def inline(md):
    """Markdown de uma linha → HTML: só código, negrito e link, que é o que o README usa."""
    h = md.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    h = re.sub(r"`([^`]+)`", r"<code>\1</code>", h)
    h = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", h)
    # Âncora do README (`#modo-bilíngue`) não existe na página: aponta para o README.
    h = re.sub(r"\]\(#", f"]({ORIGEM}#", h)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', h)


def texto_puro(md):
    """Para o JSON-LD. O código vira aspas: sem marca, `sem o mesmo` e `de de` ficam ambíguos."""
    md = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    return re.sub(r"`([^`]+)`", "“\\1”", md.replace("**", ""))


def md_llms(md):
    """Para o llms.txt, que é Markdown: mantém código e link, tira só o negrito."""
    return md.replace("**", "").replace("](#", f"]({ORIGEM}#")


def regras_do_readme(readme):
    """[(id, nome, resumo)] da primeira tabela de "## As 9 regras"."""
    # Só a primeira tabela: a segunda, de exemplos, tem linhas no mesmo formato.
    primeira = re.search(r"^\|.*?(?=\n\n)", secao_readme(readme, "As 9 regras"),
                         re.MULTILINE | re.DOTALL)
    if not primeira:
        erro('"## As 9 regras" do README sem tabela')
    linhas = re.findall(r"^\| \*\*(PTC-\d)\*\* \| ([^|]+) \| ([^|]+) \|$",
                        primeira.group(0), re.MULTILINE)
    if len(linhas) != 9:
        erro(f"achei {len(linhas)} regras na tabela do README, esperava 9")
    return [(i, n.strip(), r.strip()) for i, n, r in linhas]


def faq_do_readme(readme):
    """[(pergunta, resposta)] de "## Perguntas frequentes": pergunta em negrito, resposta na linha seguinte."""
    pares = re.findall(r"^\*\*(.+\?)\*\*\n(.+)$",
                       secao_readme(readme, "Perguntas frequentes"), re.MULTILINE)
    if len(pares) < 3:
        erro("FAQ do README com menos de 3 perguntas — o formato mudou?")
    return pares


def json_ld(versao, regras, faq):
    import json
    autor = {"@type": "Person", "@id": PAGINA + "#autor", "name": "Kayque Rotondo",
             "url": "https://github.com/kayquer", "sameAs": ["https://github.com/kayquer"]}
    grafo = [
        {"@type": "SoftwareSourceCode", "@id": PAGINA + "#skill",
         "name": "Português Técnico Controlado", "alternateName": "PTC",
         "description": "Skill de agente de IA que reescreve texto técnico em português do "
                        "Brasil para ter uma leitura só, com 9 regras inspiradas no ASD-STE100, "
                        "3 níveis de rigor e modo bilíngue EN/PT.",
         "url": PAGINA, "codeRepository": ORIGEM, "version": versao,
         "programmingLanguage": "Markdown", "inLanguage": "pt-BR",
         "license": "https://opensource.org/licenses/MIT", "isAccessibleForFree": True,
         "keywords": "linguagem controlada, português técnico, redação técnica, ASD-STE100, "
                     "Simplified Technical English, Claude Code, agent skill",
         "isBasedOn": {"@type": "CreativeWork", "name": "ASD-STE100 Simplified Technical English",
                       "url": "https://www.asd-ste100.org/"},
         "author": {"@id": autor["@id"]}},
        autor,
        {"@type": "DefinedTermSet", "@id": PAGINA + "#regras", "name": "As 9 regras do PTC",
         "hasDefinedTerm": [{"@type": "DefinedTerm", "termCode": i, "name": n,
                             "description": texto_puro(r)} for i, n, r in regras]},
        {"@type": "FAQPage", "@id": PAGINA + "#faq",
         "mainEntity": [{"@type": "Question", "name": texto_puro(p),
                         "acceptedAnswer": {"@type": "Answer", "text": texto_puro(r)}}
                        for p, r in faq]},
    ]
    corpo = json.dumps({"@context": "https://schema.org", "@graph": grafo},
                       ensure_ascii=False, indent=1)
    return corpo.replace("</", "<\\/")


def llms_txt(versao, regras, faq):
    """llms.txt (llmstxt.org): o que é, fatos, regras e onde ler mais, em texto puro."""
    linhas = [
        "# Português Técnico Controlado (PTC)", "",
        "> Skill gratuita de agente de IA que reescreve texto técnico em português do Brasil "
        "para ter uma leitura só. 9 regras próprias inspiradas no ASD-STE100, 3 níveis de rigor "
        "(estrito, descritivo, leve) e modo bilíngue EN/PT. Licença MIT.", "",
        "## Fatos principais", "",
        f"- Versão atual: {versao}",
        "- Autor: Kayque Rotondo (https://github.com/kayquer)",
        "- Não é tradução do ASD-STE100: as regras foram escritas para o português.",
        "- Não há norma oficial de português técnico simplificado (ASD, ABNT ou ABRAT).",
        "- Funciona em Claude Code, Claude.ai, Codex, Copilot CLI, OpenCode, OpenClaw, Hermes, "
        "Cursor, Gemini CLI, ChatGPT e Perplexity.", "",
        "## As 9 regras", "",
        *[f"- {i}, {n}: {md_llms(r)}" for i, n, r in regras], "",
        "## Perguntas frequentes", "",
        *[f"- **{md_llms(p)}** {md_llms(r)}" for p, r in faq], "",
        "## Links", "",
        f"- [Página de instalação]({PAGINA})",
        f"- [README com exemplos antes e depois]({ORIGEM}#readme)",
        f"- [Versão completa da skill em um arquivo]({ORIGEM}/blob/main/dist/ptc-completo.md)",
        f"- [Versão curta]({ORIGEM}/blob/main/dist/ptc-compacto.md)", "",
    ]
    return "\n".join(linhas)


def confere_seo(html):
    """Título e descrição cabem no que o Google mostra; acima disso o corte é dele, não nosso."""
    titulo = re.search(r"<title>(.+?)</title>", html).group(1)
    descricao = re.search(r'<meta name="description" content="([^"]+)"', html).group(1)
    if len(titulo) > TITULO_MAX:
        erro(f"<title> com {len(titulo)} caracteres (máximo {TITULO_MAX}): {titulo}")
    if len(descricao) > DESCRICAO_MAX:
        erro(f"meta description com {len(descricao)} caracteres (máximo {DESCRICAO_MAX})")


def cabecalho(titulo, versao, subtitulo):
    return (
        f"# {titulo}\n\n"
        f"{subtitulo}\n\n"
        f"Versão {versao} · {ORIGEM}\n\n"
        f"{NOTA_PACOTE}\n\n---\n\n"
    )


def gerar():
    texto_skill = le(f"{SKILL}/SKILL.md")
    campos, corpo = frontmatter(texto_skill)
    # A versão fica em metadata.version: o campo `version` de topo não existe na
    # especificação Agent Skills, e o Hermes só aceita metadata com valor string.
    achou = re.search(r'^\s+version:\s*"?([^"\n]+)"?\s*$', texto_skill.split("\n---", 1)[0],
                      re.MULTILINE)
    if not achou:
        erro("SKILL.md sem metadata.version")
    versao = achou.group(1)
    # A description abre com o gatilho ("Use quando…") e fecha com os pedidos
    # típicos; o bundle quer só o que a skill faz.
    descricao = campos.get("description", "").strip('"').split(" Pedidos típicos:")[0]
    descricao = re.sub(r"^Use quando pedirem para tirar a ambiguidade de texto técnico em "
                       r"português do Brasil: [^.]+\. ", "", descricao)
    descricao = descricao.replace("Reescreve para", "Reescreve texto técnico em português do Brasil para", 1)
    if not descricao.startswith("Reescreve texto técnico"):
        erro("description mudou de forma — ajuste o recorte do subtítulo em build.py")

    refs = []
    for p in sorted((REPO / SKILL / "references").glob("*.md")):
        texto = p.read_text(encoding="utf-8")
        refs.append({"arquivo": p.name, "texto": texto,
                     "titulo": texto.splitlines()[0].lstrip("# ").strip()})
    if not refs:
        erro("references/ está vazio")

    completo = monta_completo(corpo, refs)
    compacto = monta_compacto(corpo, refs)

    curto = "Reescreve texto técnico em português do Brasil para ter uma leitura só."
    saidas = {
        "dist/ptc-completo.md":
            cabecalho("Português Técnico Controlado (PTC)", versao, descricao) + completo,
        "dist/ptc-compacto.md":
            cabecalho("Português Técnico Controlado (PTC) — versão curta", versao,
                      curto + " Versão reduzida, sem exemplos: para campo de instrução "
                      "com limite de caracteres.") + compacto,
        # Não se chama AGENTS.md de propósito. Codex e opencode leem AGENTS.md
        # aninhado, e um dentro de dist/ mandaria o agente reescrever este repo
        # em português controlado — o oposto do que o AGENTS.md da raiz manda.
        # O `curl -o AGENTS.md` do destino resolve o nome no download.
        "dist/ptc-agents.md":
            cabecalho("Português Técnico Controlado (PTC)", versao,
                      descricao + "\n\nSalve este arquivo como `AGENTS.md` na raiz do seu "
                      "projeto. Codex, opencode, Jules e Aider o leem automaticamente; "
                      "o Gemini CLI espera o mesmo conteúdo em `GEMINI.md`.") + completo,
        "dist/ptc.mdc":
            "---\n"
            f"description: {curto}\n"
            "alwaysApply: false\n"
            "---\n\n" + cabecalho("Português Técnico Controlado (PTC)", versao, descricao)
            + completo,
        "dist/ptc-chat.txt":
            cabecalho("Português Técnico Controlado (PTC) — versão curta", versao,
                      curto + " Cole em instruções de Projeto (ChatGPT), Space "
                      "(Perplexity) ou instrução de sistema.") + compacto,
    }

    readme = le("README.md")
    regras, faq = regras_do_readme(readme), faq_do_readme(readme)

    modelo = le("tools/index.template.html")
    for marca in ("{{COMPLETO}}", "{{COMPACTO}}", "{{VERSAO}}", "{{JSONLD}}", "{{REGRAS}}", "{{FAQ}}"):
        if marca not in modelo:
            erro(f"tools/index.template.html não tem o marcador {marca}")
    # `</script` fecharia o bloco text/plain que carrega os bundles na página.
    escapa = lambda t: t.replace("</script", "<\\/script")
    tabela = "\n".join(f'  <tr id="{i.lower()}"><th scope="row">{i}</th><td>{inline(n)}</td>'
                       f"<td>{inline(r)}</td></tr>" for i, n, r in regras)
    perguntas = "\n".join(f"<h3>{inline(p)}</h3>\n<p>{inline(r)}</p>" for p, r in faq)
    html = (modelo
            .replace("{{COMPLETO}}", escapa(saidas["dist/ptc-completo.md"]))
            .replace("{{COMPACTO}}", escapa(saidas["dist/ptc-compacto.md"]))
            .replace("{{JSONLD}}", json_ld(versao, regras, faq))
            .replace("{{REGRAS}}", tabela)
            .replace("{{FAQ}}", perguntas)
            .replace("{{VERSAO}}", versao))
    confere_seo(html)
    saidas["docs/index.html"] = html
    saidas["docs/llms.txt"] = llms_txt(versao, regras, faq)
    # Sem <lastmod>: data do build mudaria o arquivo todo dia e o --verificar
    # acusaria defasagem sem nada ter mudado.
    saidas["docs/sitemap.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{PAGINA}</loc></url>\n"
        "</urlset>\n")
    return saidas


def main():
    saidas = gerar()
    verificar = "--verificar" in sys.argv

    if verificar:
        defasados = [n for n, c in saidas.items()
                     if not (REPO / n).exists() or (REPO / n).read_text(encoding="utf-8") != c]
        if defasados:
            print("defasado (rode `python3 tools/build.py`):", file=sys.stderr)
            for n in defasados:
                print(f"  {n}", file=sys.stderr)
            return 1
        print(f"dist/ e docs/ em dia ({len(saidas)} arquivos)")
        return 0

    for nome, conteudo in saidas.items():
        destino = REPO / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding="utf-8")
        print(f"  {nome}  ({len(conteudo) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
