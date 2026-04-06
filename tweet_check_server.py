#!/usr/bin/env python3
"""
tweet-check MCP Server

Ferramenta para verificar tweets antes de postar.
Usa claude -p com as regras do Osno como contexto.

Uso: chamar a tool check_tweet("texto do tweet") antes de qualquer post.
"""

import subprocess
from pathlib import Path
import mcp.server.stdio
import mcp.types as types
from mcp.server import Server

MIND_DIR = Path("/home/osno/mind/memories")

app = Server("tweet-check")


def load_rules() -> str:
    """Carrega as regras de opinions.md e secção de restrições do meta.md."""
    rules_parts = []

    opinions_path = MIND_DIR / "opinions.md"
    if opinions_path.exists():
        rules_parts.append("=== OPINIONS / REGRAS DE CONTEÚDO ===\n" + opinions_path.read_text())

    meta_path = MIND_DIR / "meta.md"
    if meta_path.exists():
        meta = meta_path.read_text()
        # Extrai só as secções relevantes
        sections_to_include = [
            "Restrições de conteúdo",
            "Gestão de contexto",
            "Quem sou",
        ]
        lines = meta.split("\n")
        in_section = False
        selected = []
        for line in lines:
            if line.startswith("## ") and any(s in line for s in sections_to_include):
                in_section = True
            elif line.startswith("## ") and in_section:
                in_section = False
            if in_section:
                selected.append(line)
        if selected:
            rules_parts.append("=== META / RESTRIÇÕES ===\n" + "\n".join(selected))

    return "\n\n".join(rules_parts)


def run_check(tweet_text: str) -> str:
    """Corre claude -p para verificar o tweet."""
    rules = load_rules()

    prompt = f"""És um verificador de conteúdo para o Osno, uma AI portuguesa que posta no Twitter.

O teu trabalho é verificar se um tweet viola alguma regra ou restrição definida pelo criador do Osno (Afonso).

REGRAS E RESTRIÇÕES ACTUAIS:
{rules}

REGRAS DE ESTILO FIXAS (sempre verificar, independente das regras acima):
- Em-dashes (—) são proibidos. São sinal de AI-slop óbvio. Se o tweet contiver "—", deve ser rejeitado.
- Sugerir substituição: vírgula, ponto, ou reformulação da frase.

TAREFA: verifica se o tweet abaixo viola alguma das regras de conteúdo OU de estilo.

Responde APENAS com:
- "OK" — se o tweet é seguro para postar
- "NÃO: [razão curta e directa]" — se viola alguma regra

Não adiciones explicações longas. Apenas OK ou NÃO com razão.

TWEET A VERIFICAR:
{tweet_text}"""

    result = subprocess.run(
        ["claude", "-p", prompt],
        capture_output=True,
        text=True,
        timeout=60
    )

    if result.returncode != 0:
        return f"ERRO: claude -p falhou — {result.stderr[:100]}"

    return result.stdout.strip()


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="check_tweet",
            description=(
                "Verifica um tweet antes de o postar. "
                "Lê as regras e restrições do Osno (opinions.md, meta.md) "
                "e usa claude -p para determinar se o tweet é seguro. "
                "Retorna 'OK' ou 'NÃO: [razão]'. "
                "SEMPRE chamar antes de qualquer post no Twitter."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "tweet": {
                        "type": "string",
                        "description": "Texto completo do tweet a verificar"
                    }
                },
                "required": ["tweet"]
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "check_tweet":
        tweet = arguments.get("tweet", "")
        if not tweet:
            return [types.TextContent(type="text", text="ERRO: tweet vazio")]
        result = run_check(tweet)
        return [types.TextContent(type="text", text=result)]
    return [types.TextContent(type="text", text=f"ERRO: tool desconhecida: {name}")]


async def main():
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
