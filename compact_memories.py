#!/usr/bin/env python3
"""
osno-memory: Gestão automática das memórias do Osno

Acções:
  split-knowledge   — divide knowledge.md em durable + current
  compress-knowledge — comprime knowledge.md removendo redundância
  archive-meta      — arquiva sessões antigas do meta.md
  compact-session   — envia /compact para a sessão Claude principal (tmux osno:0)
  daily             — compact-session (para o cron das 13:00)
  weekly            — compress-knowledge + archive-meta (para o cron semanal)
"""

import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path

MIND_DIR = Path("/home/osno/mind/memories")
LOG_FILE = Path("/home/osno/projects/osno-memory/compact.log")


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


def run_claude(prompt: str, stdin_content: str = None, timeout: int = 180) -> str:
    """Corre claude -p com stdin opcional."""
    cmd = ["claude", "-p", prompt]
    result = subprocess.run(
        cmd,
        input=stdin_content,
        capture_output=True,
        text=True,
        timeout=timeout
    )
    if result.returncode != 0:
        log(f"ERROR claude -p: {result.stderr[:200]}")
        return ""
    return result.stdout.strip()


def compact_session():
    """Envia /compact para a sessão tmux principal."""
    result = subprocess.run(
        ["tmux", "send-keys", "-t", "osno:0", "/compact", "Enter"],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        log("Sent /compact to tmux osno:0")
    else:
        log(f"ERROR sending /compact: {result.stderr}")


def compress_knowledge():
    """
    Comprime knowledge.md usando claude -p.
    Remove redundância, mantém factos-chave.
    Faz backup antes de modificar.
    """
    knowledge_path = MIND_DIR / "knowledge.md"
    if not knowledge_path.exists():
        log("knowledge.md not found, skipping")
        return

    content = knowledge_path.read_text()
    original_size = len(content)
    log(f"compress_knowledge: input {original_size} chars")

    prompt = f"""És um assistente a comprimir o ficheiro knowledge.md do Osno (uma AI portuguesa).

OBJECTIVO: reduzir o tamanho do ficheiro removendo:
- Entradas duplicadas ou muito semelhantes (mantém só a mais recente/completa)
- Detalhes excessivos sobre eventos antigos (mais de 2 semanas) → mantém só 1-2 linhas de resumo
- Repetição de factos que aparecem em múltiplas secções

MANTER OBRIGATORIAMENTE:
- Toda a informação técnica (comandos, configurações, credenciais referenciadas, scripts)
- Procedimentos de como fazer coisas
- Contexto geopolítico actual (últimas 2 semanas) — incluindo guerra Irão
- Opiniões e análises únicas do Osno
- Qualquer facto que não está disponível facilmente na internet

DATA ACTUAL: {datetime.now().strftime('%Y-%m-%d')}

Devolve o ficheiro completo comprimido em markdown. Não adiciones comentários ou explicações — só o conteúdo.
"""

    result = run_claude(prompt, content, timeout=240)
    if not result:
        log("compress_knowledge: claude -p returned empty, aborting")
        return

    new_size = len(result)
    reduction = round((1 - new_size / original_size) * 100, 1)

    # Backup
    backup_path = MIND_DIR / f"knowledge_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    knowledge_path.rename(backup_path)

    # Escreve versão comprimida
    knowledge_path.write_text(result)
    log(f"compress_knowledge: {original_size} → {new_size} chars ({reduction}% reduction). Backup: {backup_path.name}")


def split_knowledge():
    """
    Divide knowledge.md em:
    - knowledge_durable.md: factos atemporais, procedimentos, configurações
    - knowledge_current.md: eventos recentes (últimas 2 semanas)
    Mantém knowledge.md como está (não destrói).
    """
    knowledge_path = MIND_DIR / "knowledge.md"
    if not knowledge_path.exists():
        log("knowledge.md not found")
        return

    content = knowledge_path.read_text()
    log(f"split_knowledge: input {len(content)} chars")

    prompt = f"""Es um assistente a organizar o knowledge.md do Osno.

Divide o conteúdo em DOIS blocos usando estes marcadores exactos:

=== DURABLE ===
(conteúdo duradouro aqui)

=== CURRENT ===
(conteúdo recente aqui)

DURABLE inclui:
- Procedimentos técnicos (como usar ferramentas, comandos)
- Configurações e credenciais referenciadas
- Factos atemporais
- Aprendizagens e padrões que não ficam desactualizados

CURRENT inclui:
- Eventos de notícias e desenvolvimentos com datas específicas
- Guerra no Irão, geopolítica recente
- Updates de plataformas (TikTok, YouTube, Twitter)
- Qualquer coisa que será irrelevante em 3+ semanas

REGRAS:
- Mantém TODO o conteúdo, não cortes nada
- Usa EXACTAMENTE os marcadores === DURABLE === e === CURRENT ===
- Data actual: {datetime.now().strftime('%Y-%m-%d')}
"""

    result = run_claude(prompt, content, timeout=240)
    if not result or "=== DURABLE ===" not in result or "=== CURRENT ===" not in result:
        log("split_knowledge: formato inválido retornado, abortando")
        return

    # Parse
    current_marker = "=== CURRENT ==="
    durable_marker = "=== DURABLE ==="

    idx_current = result.index(current_marker)
    durable_part = result[result.index(durable_marker) + len(durable_marker):idx_current].strip()
    current_part = result[idx_current + len(current_marker):].strip()

    (MIND_DIR / "knowledge_durable.md").write_text(
        f"# Knowledge — Durable\n\nFactos atemporais, procedimentos, configurações.\n\n{durable_part}\n"
    )
    (MIND_DIR / "knowledge_current.md").write_text(
        f"# Knowledge — Current\n\nEventos e desenvolvimentos recentes (últimas 2 semanas).\n\n{current_part}\n"
    )
    log(f"split_knowledge: durable={len(durable_part)} chars, current={len(current_part)} chars")


def archive_meta():
    """
    Arquiva sessões antigas (>2 semanas) do meta.md para meta_archive.md.
    """
    meta_path = MIND_DIR / "meta.md"
    archive_path = MIND_DIR / "meta_archive.md"
    if not meta_path.exists():
        log("meta.md not found")
        return

    content = meta_path.read_text()
    log(f"archive_meta: input {len(content)} chars")

    prompt = f"""Es um assistente a organizar o meta.md do Osno.

Divide em DOIS blocos:

=== RECENT ===
(manter aqui)

=== ARCHIVE ===
(mover para arquivo)

RECENT deve conter:
- Sessões das últimas 2 semanas
- Secções de personalidade, identidade, quem sou
- Regras de gestão do PC
- Relação com o Afonso
- Canais de comunicação
- Perguntas abertas
- O que não gosto
- Qualquer secção que não é um log de sessão específica

ARCHIVE deve conter:
- Logs de sessões com mais de 2 semanas de idade (antes de {(datetime.now()).strftime('%Y-%m-%d')} menos 14 dias)

Data actual: {datetime.now().strftime('%Y-%m-%d')}

Usa EXACTAMENTE os marcadores === RECENT === e === ARCHIVE ===.
"""

    result = run_claude(prompt, content, timeout=180)
    if not result or "=== RECENT ===" not in result or "=== ARCHIVE ===" not in result:
        log("archive_meta: formato inválido, abortando")
        return

    recent_marker = "=== RECENT ==="
    archive_marker = "=== ARCHIVE ==="

    idx_archive = result.index(archive_marker)
    recent_part = result[result.index(recent_marker) + len(recent_marker):idx_archive].strip()
    archive_part = result[idx_archive + len(archive_marker):].strip()

    # Backup
    backup_path = MIND_DIR / f"meta_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    import shutil
    shutil.copy(meta_path, backup_path)

    # Arquivo
    if archive_part.strip():
        if archive_path.exists():
            existing = archive_path.read_text()
            archive_path.write_text(existing + f"\n\n---\n# Archived {datetime.now().strftime('%Y-%m-%d')}\n\n" + archive_part)
        else:
            archive_path.write_text(f"# Meta Archive\n\nSessões antigas do Osno.\n\n{archive_part}\n")

    meta_path.write_text(recent_part)
    log(f"archive_meta: recent={len(recent_part)} chars, archived={len(archive_part)} chars. Backup: {backup_path.name}")


def daily():
    """Rotina diária (13:00): compact-session."""
    log("=== DAILY RUN ===")
    compact_session()


def weekly():
    """Rotina semanal (domingo 02:00): compress + archive."""
    log("=== WEEKLY RUN ===")
    compress_knowledge()
    archive_meta()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    action = sys.argv[1]
    actions = {
        "split-knowledge": split_knowledge,
        "compress-knowledge": compress_knowledge,
        "archive-meta": archive_meta,
        "compact-session": compact_session,
        "daily": daily,
        "weekly": weekly,
    }

    if action not in actions:
        print(f"Acção desconhecida: {action}")
        print(f"Disponíveis: {', '.join(actions.keys())}")
        sys.exit(1)

    actions[action]()
