"""Relatório editorial local e somente leitura para o RATEC AI HUB.

Lê apenas as métricas de publicações TikTok já presentes em estado.json.
Não faz chamadas de rede, não imprime credenciais e não modifica arquivos de estado.
"""
from __future__ import annotations
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any


def _number(value: Any) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def valid_posts(state: dict[str, Any]) -> list[dict[str, Any]]:
    tiktok = state.get("tiktok")
    if not isinstance(tiktok, dict):
        return []
    posts = tiktok.get("posts")
    if not isinstance(posts, list):
        return []
    valid = []
    for post in posts:
        if not isinstance(post, dict):
            continue
        views = _number(post.get("views"))
        if views <= 0:
            continue
        valid.append({
            "category": str(post.get("cat") or "sem categoria").replace("|", "/").replace("\n", " "),
            "hook": str(post.get("gancho") if post.get("gancho") is not None else "sem gancho").replace("|", "/").replace("\n", " "),
            "views": views,
            "likes": _number(post.get("likes")),
            "comments": _number(post.get("comments")),
            "shares": _number(post.get("shares")),
        })
    return valid


def _aggregate(posts: list[dict[str, Any]], field: str, min_samples: int = 3) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for post in posts:
        groups[post[field]].append(post)
    result = []
    for name, items in groups.items():
        views = [p["views"] for p in items]
        total_views = sum(views)
        total_interactions = sum(p["likes"] + p["comments"] + p["shares"] for p in items)
        result.append({
            "name": name,
            "samples": len(items),
            "median_views": median(views),
            "average_views": total_views / len(items),
            "engagement_rate": total_interactions / total_views if total_views else 0.0,
            "eligible": len(items) >= min_samples,
        })
    return sorted(result, key=lambda item: (item["eligible"], item["median_views"]), reverse=True)


def _hook_label(value: str) -> str:
    try:
        return str(int(value) + 1)
    except (TypeError, ValueError):
        return value


def analyze(state: dict[str, Any], min_samples: int = 3) -> dict[str, Any]:
    posts = valid_posts(state)
    total_views = sum(p["views"] for p in posts)
    interactions = sum(p["likes"] + p["comments"] + p["shares"] for p in posts)
    categories = _aggregate(posts, "category", min_samples)
    hooks = _aggregate(posts, "hook", min_samples)
    eligible_categories = [x for x in categories if x["eligible"]]
    eligible_hooks = [x for x in hooks if x["eligible"]]
    suggestions = []
    if eligible_categories:
        best = eligible_categories[0]
        suggestions.append(
            f"Teste mais vídeos da categoria '{best['name']}' com base em {best['samples']} publicações."
        )
    else:
        suggestions.append("Ainda faltam amostras por categoria; acumule pelo menos 3 vídeos por grupo.")
    if eligible_hooks:
        best = eligible_hooks[0]
        suggestions.append(
            f"O gancho nº {_hook_label(best['name'])} teve a maior mediana de visualizações entre os grupos com amostra suficiente."
        )
    else:
        suggestions.append("Ainda faltam amostras por gancho; evite declarar um vencedor com poucos vídeos.")
    return {
        "posts_analyzed": len(posts),
        "total_views": int(total_views),
        "median_views": median([p["views"] for p in posts]) if posts else 0,
        "engagement_rate": interactions / total_views if total_views else 0.0,
        "categories": categories,
        "hooks": hooks,
        "suggestions": suggestions,
        "minimum_samples": min_samples,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# RATEC AI HUB — relatório editorial",
        "",
        "Relatório local e somente leitura. Os resultados são descritivos, não garantem alcance ou vendas.",
        "",
        "## Visão geral",
        f"- Publicações com métricas: {report['posts_analyzed']}",
        f"- Visualizações somadas: {report['total_views']:,}".replace(",", "."),
        f"- Mediana de visualizações: {report['median_views']:,.0f}".replace(",", "."),
        f"- Engajamento observado: {report['engagement_rate']:.2%}",
        "",
        f"## Categorias (mínimo de {report['minimum_samples']} publicações)",
        "| Categoria | Amostras | Mediana de views | Engajamento |",
        "|---|---:|---:|---:|",
    ]
    for item in report["categories"]:
        lines.append(
            f"| {_hook_label(item['name'])} | {item['samples']} | {item['median_views']:,.0f} | {item['engagement_rate']:.2%} |"
            .replace(",", ".")
        )
    if not report["categories"]:
        lines.append("| Sem dados | 0 | — | — |")
    lines += [
        "",
        f"## Ganchos (mínimo de {report['minimum_samples']} publicações)",
        "| Gancho (numeração a partir de 1) | Amostras | Mediana de views | Engajamento |",
        "|---|---:|---:|---:|",
    ]
    for item in report["hooks"]:
        lines.append(
            f"| {item['name']} | {item['samples']} | {item['median_views']:,.0f} | {item['engagement_rate']:.2%} |"
            .replace(",", ".")
        )
    if not report["hooks"]:
        lines.append("| Sem dados | 0 | — | — |")
    lines += ["", "## Próximos experimentos"]
    lines.extend(f"- {suggestion}" for suggestion in report["suggestions"])
    lines += [
        "",
        "## Como interpretar",
        "- Compare medianas, não apenas um vídeo isolado.",
        "- Só considere grupos com a quantidade mínima de publicações.",
        "- Visualizações e engajamento não equivalem a cliques ou comissões.",
        "- O relatório não altera automaticamente a seleção de produtos, horários ou ganchos.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Relatório editorial local RATEC — somente leitura")
    parser.add_argument("--input", default="estado.json", help="Arquivo de estado JSON")
    parser.add_argument("--output", help="Arquivo Markdown opcional; sem ele, imprime no terminal")
    parser.add_argument("--min-samples", type=int, default=3, help="Amostras mínimas por grupo")
    args = parser.parse_args()
    if args.min_samples < 1:
        parser.error("--min-samples precisa ser pelo menos 1")
    try:
        with open(args.input, "r", encoding="utf-8") as file:
            state = json.load(file)
        if not isinstance(state, dict):
            raise ValueError("O arquivo de estado precisa conter um objeto JSON.")
        report = render_markdown(analyze(state, args.min_samples))
        if args.output:
            target = Path(args.output)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(report, encoding="utf-8")
            print("Relatório salvo em:", target)
        else:
            print(report)
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(2, f"Erro ao analisar métricas: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
