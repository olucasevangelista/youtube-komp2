#!/usr/bin/env python3
"""
YouTube Channel Analyzer
Extrai os últimos N vídeos de canais do YouTube e analisa com IA.

Dependências:
    pip install yt-dlp anthropic
"""

import os
import sys
from datetime import datetime, timedelta

import anthropic
import yt_dlp


# =============================================================================
# CONFIGURAÇÕES (edite aqui antes de rodar)
# =============================================================================

CANAIS = [
    "https://www.youtube.com/@ImanGadzhiBusiness"
]

ULTIMOS_N_VIDEOS = 7
FILTRO_MIN_VIEWS = 0        # 0 = sem filtro  |  ex: 10000 para +10k views
FILTRO_PALAVRA_CHAVE = ""   # "" = sem filtro  |  ex: "python" filtra título/descrição
FILTRO_ULTIMOS_DIAS = 0     # 0 = sem filtro  |  ex: 30 para vídeos dos últimos 30 dias
ANALISE_IA = True           # False = pula a Etapa 4 (análise com Claude)

# =============================================================================


# ─────────────────────────────────────────────────────────
# EXTRAÇÃO DE VÍDEOS
# ─────────────────────────────────────────────────────────

def listar_ids_do_canal(url_canal: str, n_videos: int) -> tuple[list[str], str]:
    """
    Usa extract_flat=True para obter a lista de IDs do canal sem baixar
    metadados completos de cada vídeo (rápido).
    Retorna (lista_de_ids, nome_do_canal).
    """
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "playlistend": n_videos,
        "ignoreerrors": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url_canal, download=False)

            if not info:
                print(f"  [AVISO] Não foi possível acessar: {url_canal}")
                return [], url_canal

            canal_nome = info.get("channel") or info.get("uploader") or url_canal
            entries = info.get("entries") or []

            ids = []
            for entry in entries[:n_videos]:
                if entry and entry.get("id"):
                    ids.append(entry["id"])

            return ids, canal_nome

    except Exception as e:
        print(f"  [ERRO] Falha ao listar canal {url_canal}: {e}")
        return [], url_canal


def buscar_metadados_video(video_id: str, canal_nome: str) -> dict | None:
    """
    Busca metadados completos de um vídeo sem baixar o arquivo de vídeo.
    Retorna dict com os dados ou None em caso de falha.
    """
    url = f"https://www.youtube.com/watch?v={video_id}"
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            if not info:
                return None

            return {
                "titulo": info.get("title") or "Sem título",
                "url": url,
                "views": info.get("view_count") or 0,
                "likes": info.get("like_count") or 0,
                "data_publicacao": info.get("upload_date") or "",
                "descricao": (info.get("description") or "")[:300],
                "duracao": info.get("duration") or 0,
                "canal": canal_nome,
            }

    except Exception as e:
        print(f"    [AVISO] Falha ao buscar vídeo {video_id}: {e}")
        return None


def extrair_videos_do_canal(url_canal: str, n_videos: int) -> list[dict]:
    """
    Pipeline completo: lista IDs via extract_flat, depois busca metadados
    individuais para ter views, likes, descrição e duração.
    """
    ids, canal_nome = listar_ids_do_canal(url_canal, n_videos)

    if not ids:
        return []

    print(f"  {len(ids)} ID(s) encontrado(s) — buscando metadados...", flush=True)

    videos = []
    for i, vid_id in enumerate(ids, 1):
        print(f"    [{i}/{len(ids)}] {vid_id}", flush=True)
        dado = buscar_metadados_video(vid_id, canal_nome)
        if dado:
            videos.append(dado)

    return videos


# ─────────────────────────────────────────────────────────
# FILTROS
# ─────────────────────────────────────────────────────────

def aplicar_filtros(videos: list[dict]) -> list[dict]:
    """Aplica os filtros configurados no topo do script."""
    filtrados = []

    for video in videos:
        # Filtro por views mínimas
        if FILTRO_MIN_VIEWS > 0 and video["views"] < FILTRO_MIN_VIEWS:
            continue

        # Filtro por palavra-chave no título ou descrição
        if FILTRO_PALAVRA_CHAVE:
            kw = FILTRO_PALAVRA_CHAVE.lower()
            titulo = (video.get("titulo") or "").lower()
            descricao = (video.get("descricao") or "").lower()
            if kw not in titulo and kw not in descricao:
                continue

        # Filtro por data de publicação
        if FILTRO_ULTIMOS_DIAS > 0:
            data_str = video.get("data_publicacao") or ""
            if len(data_str) == 8:
                try:
                    data_video = datetime.strptime(data_str, "%Y%m%d")
                    limite = datetime.now() - timedelta(days=FILTRO_ULTIMOS_DIAS)
                    if data_video < limite:
                        continue
                except ValueError:
                    pass  # data inválida: deixa passar

        filtrados.append(video)

    return filtrados


# ─────────────────────────────────────────────────────────
# FORMATAÇÃO
# ─────────────────────────────────────────────────────────

def fmt_numero(n) -> str:
    if not n:
        return "N/A"
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def fmt_duracao(segundos: int) -> str:
    if not segundos:
        return "N/A"
    h = segundos // 3600
    m = (segundos % 3600) // 60
    s = segundos % 60
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_data(data_str: str) -> str:
    if not data_str or len(data_str) != 8:
        return "N/A"
    return f"{data_str[6:8]}/{data_str[4:6]}/{data_str[:4]}"


def imprimir_video(video: dict, idx: int | None = None):
    prefixo = f"  {idx:>2}. " if idx is not None else "   -  "
    print(f"{prefixo}{video['titulo']}")
    print(f"       URL   : {video['url']}")
    print(f"       Views : {fmt_numero(video['views'])}  |  "
          f"Likes: {fmt_numero(video['likes'])}  |  "
          f"Duração: {fmt_duracao(video['duracao'])}  |  "
          f"Data: {fmt_data(video['data_publicacao'])}")
    if video.get("descricao"):
        desc = video["descricao"][:120].replace("\n", " ")
        print(f"       Desc  : {desc}…")
    print()


# ─────────────────────────────────────────────────────────
# ANÁLISE COM IA
# ─────────────────────────────────────────────────────────

def preparar_dados_para_ia(videos: list[dict]) -> str:
    linhas = []
    for i, v in enumerate(videos, 1):
        linhas += [
            f"--- Vídeo {i} ---",
            f"Canal: {v.get('canal', 'N/A')}",
            f"Título: {v['titulo']}",
            f"URL: {v['url']}",
            f"Views: {fmt_numero(v['views'])}",
            f"Likes: {fmt_numero(v['likes'])}",
            f"Data: {fmt_data(v['data_publicacao'])}",
            f"Duração: {fmt_duracao(v['duracao'])}",
        ]
        if v.get("descricao"):
            linhas.append(f"Descrição: {v['descricao'][:300]}")
        linhas.append("")
    return "\n".join(linhas)


def analisar_com_ia(videos: list[dict]) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return (
            "[ERRO] Variável de ambiente ANTHROPIC_API_KEY não encontrada.\n"
            "Configure com: export ANTHROPIC_API_KEY='sua-chave-aqui'"
        )

    client = anthropic.Anthropic(api_key=api_key)
    dados = preparar_dados_para_ia(videos)

    prompt = f"""Analise os seguintes vídeos do YouTube e forneça insights práticos:

{dados}

Identifique e responda:

1. **Tendências de conteúdo**: Que tipos de conteúdo estão sendo publicados? Há padrões temáticos?
2. **Temas recorrentes**: Quais assuntos aparecem com mais frequência nos títulos e descrições?
3. **O que está performando bem**: Com base em views e likes, quais vídeos/temas têm melhor desempenho?
4. **Sugestões de pautas**: Baseado nos dados, que temas ou formatos poderiam gerar bons resultados?

Use os dados concretos para embasar as conclusões. Seja direto e prático."""

    print("  Aguardando resposta da IA", end="", flush=True)
    partes = []

    try:
        with client.messages.stream(
            model="claude-opus-4-5",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            for texto in stream.text_stream:
                partes.append(texto)
                print(".", end="", flush=True)

    except anthropic.AuthenticationError:
        print()
        return "[ERRO] Chave de API inválida. Verifique ANTHROPIC_API_KEY."
    except anthropic.APIConnectionError:
        print()
        return "[ERRO] Falha na conexão com a API. Verifique sua internet."
    except anthropic.RateLimitError:
        print()
        return "[ERRO] Limite de requisições atingido. Tente novamente em alguns minutos."
    except Exception as e:
        print()
        return f"[ERRO] Falha inesperada na análise: {e}"

    print(" pronto!\n")
    return "".join(partes)


# ─────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print(" YOUTUBE CHANNEL ANALYZER")
    print("=" * 70)

    # Validação básica
    if not CANAIS:
        print("\n[ERRO] Lista CANAIS está vazia. Edite o topo do script.")
        sys.exit(1)

    # Resumo da configuração
    print("\nConfigurações:")
    print(f"  Canais configurados : {len(CANAIS)}")
    print(f"  Vídeos por canal    : {ULTIMOS_N_VIDEOS}")
    print(f"  Filtro min. views   : {fmt_numero(FILTRO_MIN_VIEWS) if FILTRO_MIN_VIEWS else 'desativado'}")
    print(f"  Filtro palavra-chave: {repr(FILTRO_PALAVRA_CHAVE) if FILTRO_PALAVRA_CHAVE else 'desativado'}")
    print(f"  Filtro últimos dias : {FILTRO_ULTIMOS_DIAS if FILTRO_ULTIMOS_DIAS else 'desativado'}")

    # ── Etapa 1: Extração ────────────────────────────────
    print("\n" + "─" * 70)
    print(" ETAPA 1 — EXTRAINDO VÍDEOS")
    print("─" * 70)

    todos_os_videos: list[dict] = []

    for i, canal_url in enumerate(CANAIS, 1):
        print(f"\n[{i}/{len(CANAIS)}] {canal_url}")
        videos_canal = extrair_videos_do_canal(canal_url, ULTIMOS_N_VIDEOS)
        print(f"  Total obtido: {len(videos_canal)} vídeo(s)")
        todos_os_videos.extend(videos_canal)

    print(f"\nTotal geral extraído: {len(todos_os_videos)} vídeo(s)")

    if not todos_os_videos:
        print("\n[AVISO] Nenhum vídeo encontrado. Verifique os URLs dos canais.")
        sys.exit(0)

    # ── Etapa 2: Exibir todos os vídeos ─────────────────
    print("\n" + "─" * 70)
    print(" ETAPA 2 — VÍDEOS ENCONTRADOS")
    print("─" * 70)

    canal_atual = None
    idx = 1
    for video in todos_os_videos:
        if video.get("canal") != canal_atual:
            canal_atual = video.get("canal")
            print(f"\nCanal: {canal_atual}")
            print("  " + "-" * 50)
        imprimir_video(video, idx)
        idx += 1

    # ── Etapa 3: Filtros ─────────────────────────────────
    print("─" * 70)
    print(" ETAPA 3 — APLICANDO FILTROS")
    print("─" * 70)

    filtros_desc = []
    if FILTRO_MIN_VIEWS > 0:
        filtros_desc.append(f"views ≥ {fmt_numero(FILTRO_MIN_VIEWS)}")
    if FILTRO_PALAVRA_CHAVE:
        filtros_desc.append(f"palavra-chave={repr(FILTRO_PALAVRA_CHAVE)}")
    if FILTRO_ULTIMOS_DIAS > 0:
        filtros_desc.append(f"últimos {FILTRO_ULTIMOS_DIAS} dias")

    if filtros_desc:
        print(f"\nFiltros ativos: {' | '.join(filtros_desc)}")
    else:
        print("\nNenhum filtro ativo — todos os vídeos seguem para análise.")

    videos_filtrados = aplicar_filtros(todos_os_videos)
    print(f"Resultado: {len(videos_filtrados)} de {len(todos_os_videos)} vídeo(s) passaram.")

    if not videos_filtrados:
        print("\n[AVISO] Nenhum vídeo passou pelos filtros. Ajuste os critérios.")
        sys.exit(0)

    if filtros_desc:
        print("\nVídeos aprovados nos filtros:")
        for i, v in enumerate(videos_filtrados, 1):
            imprimir_video(v, i)

    # ── Etapa 4: Análise com IA ──────────────────────────
    print("─" * 70)
    print(" ETAPA 4 — ANÁLISE COM IA")
    print("─" * 70)

    if not ANALISE_IA:
        print("\nAnálise com IA desativada (ANALISE_IA = False).")
        print("=" * 70)
        print(" Concluído!")
        print("=" * 70)
        sys.exit(0)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("\n[AVISO] ANTHROPIC_API_KEY não configurada — pulando análise com IA.")
        print("Para ativar: export ANTHROPIC_API_KEY='sua-chave-aqui'")
        sys.exit(0)

    print(f"\nAnalisando {len(videos_filtrados)} vídeo(s) com Claude (opus-4-5)...")
    analise = analisar_com_ia(videos_filtrados)

    print("\n" + "─" * 70)
    print(" RESULTADO DA ANÁLISE")
    print("─" * 70 + "\n")
    print(analise)

    print("\n" + "=" * 70)
    print(" Análise concluída!")
    print("=" * 70)


if __name__ == "__main__":
    main()
