#!/usr/bin/env python3
"""
Hook de pre-commit para quebrar linhas longas em docstrings Google-style,
respeitando a indentacao real do contexto (base da funcao/class).

Uso:
    python fix_docstring_line_length.py arquivo.py [arquivo2.py ...]
"""

import ast
import re
import sys
from pathlib import Path

MAX_LINE_LENGTH = 88

SECTION_PATTERN = re.compile(
    r"^(Args|Returns|Raises|Yields|Note|Notes|"
    r"Example|Examples|Attributes|Todo|"
    r"References|See Also|Warning|Warnings)\s*:\s*$"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _all_lines_fit(lines: list[str]) -> bool:
    """Retorna True se todas as linhas estao dentro do limit."""
    return all(len(ln.rstrip()) <= MAX_LINE_LENGTH for ln in lines)


def _wrap_text(text: str, first_indent: str, cont_indent: str) -> list[str]:
    """Quebra texto respeitando MAX_LINE_LENGTH, sem trailing spaces."""
    words = text.split()
    if not words:
        return []

    lines: list[str] = []
    current_words: list[str] = []
    current_len = len(first_indent)
    indent = first_indent

    for word in words:
        sep = 1 if current_words else 0
        if current_len + sep + len(word) <= MAX_LINE_LENGTH or not current_words:
            current_words.append(word)
            current_len += sep + len(word)
        else:
            lines.append((indent + " ".join(current_words)).rstrip())
            indent = cont_indent
            current_words = [word]
            current_len = len(cont_indent) + len(word)

    if current_words:
        lines.append((indent + " ".join(current_words)).rstrip())

    return lines


# ---------------------------------------------------------------------------
# Parsing e classificacao
# ---------------------------------------------------------------------------


def _parse_lines(raw_lines: list[str]) -> list[dict]:
    """Faz o parse initial das linhas internas da docstring."""
    parsed = []
    for line in raw_lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if not stripped:
            parsed.append({"kind": "blank", "indent": 0, "content": ""})
        elif SECTION_PATTERN.match(stripped):
            parsed.append(
                {"kind": "section_header", "indent": indent, "content": stripped}
            )
        else:
            parsed.append({"kind": "text", "indent": indent, "content": stripped})
    return parsed


def _classify(parsed: list[dict]) -> list[dict]:
    """Classifica linhas de secoes como arg_line ou continuation."""
    in_section = False
    section_base_indent = 0
    arg_indent = 0
    result = []

    for item in parsed:
        if item["kind"] == "section_header":
            in_section = True
            section_base_indent = item["indent"]
            arg_indent = 0
            result.append(item)
            continue

        if item["kind"] == "blank":
            in_section = False
            result.append(item)
            continue

        if in_section and item["kind"] == "text":
            if arg_indent == 0 and item["indent"] > section_base_indent:
                arg_indent = item["indent"]

            if item["indent"] <= section_base_indent:
                in_section = False
                result.append(item)
            elif item["indent"] == arg_indent:
                item = dict(item, kind="arg_line")
                result.append(item)
            elif item["indent"] > arg_indent:
                item = dict(item, kind="continuation")
                result.append(item)
            else:
                result.append(item)
            continue

        result.append(item)

    return result


# ---------------------------------------------------------------------------
# Reformatacao
# ---------------------------------------------------------------------------


def _reformat_lines(classified: list[dict], doc_indent: str) -> list[str]:
    """Reformata as linhas classificadas respeitando MAX_LINE_LENGTH."""
    inner = doc_indent + "    "
    arg_ind = inner + "    "
    cont_ind = arg_ind + "    "

    output: list[str] = []
    i = 0

    while i < len(classified):
        item = classified[i]

        if item["kind"] == "blank":
            output.append("")
            i += 1

        elif item["kind"] == "section_header":
            output.append(inner + item["content"])
            i += 1

        elif item["kind"] == "arg_line":
            full_text = item["content"]
            j = i + 1
            while j < len(classified) and classified[j]["kind"] == "continuation":
                full_text += " " + classified[j]["content"]
                j += 1
            output.extend(_wrap_text(full_text, arg_ind, cont_ind))
            i = j

        elif item["kind"] == "continuation":
            output.extend(_wrap_text(item["content"], cont_ind, cont_ind))
            i += 1

        elif item["kind"] == "text":
            paragraph = item["content"]
            j = i + 1
            while j < len(classified) and classified[j]["kind"] == "text":
                paragraph += " " + classified[j]["content"]
                j += 1
            output.extend(_wrap_text(paragraph, inner, inner))
            i = j

        else:
            i += 1

    # Remove blanks extras no final
    while output and output[-1] == "":
        output.pop()

    return output


# ---------------------------------------------------------------------------
# Extracao do conteudo da docstring
# ---------------------------------------------------------------------------


def _extract_content_lines(
    raw_block: list[str],
    doc_indent: str,
    quotes: str,
) -> list[str]:
    """
    Extrai as linhas de conteudo da docstring, normalizando abertura/fechamento.

    Args:
        raw_block: Linhas brutas do arquivo que formam o bloco da docstring.
        doc_indent: Indentacao base (espacos antes das aspas).
        quotes: Estilo de aspas usado (triple double ou triple single).

    Returns:
        Lista de linhas de conteudo sem as aspas de abertura e fechamento.
    """
    inner_indent = doc_indent + "    "
    opening = raw_block[0].strip()
    first_content = opening[len(quotes) :]

    closing = raw_block[-1].strip()
    has_own_closing = closing == quotes

    if has_own_closing:
        inner_raw = raw_block[1:-1]
        last_content = ""
    else:
        last_content = closing[: -len(quotes)].strip()
        inner_raw = raw_block[1:]

    content_lines: list[str] = []

    if first_content.strip():
        content_lines.append(inner_indent + first_content.strip())

    for raw in inner_raw:
        content_lines.append(raw.rstrip("\n"))

    if last_content:
        content_lines.append(inner_indent + last_content)

    return content_lines


# ---------------------------------------------------------------------------
# Construcao do bloco final
# ---------------------------------------------------------------------------


def _build_block(
    new_inner: list[str],
    doc_indent: str,
    quotes: str,
    is_single_line_candidate: bool,
) -> list[str]:
    """
    Monta o bloco da docstring como lista de strings com newline.

    Args:
        new_inner: Linhas de conteudo reformatadas.
        doc_indent: Indentacao base.
        quotes: Estilo de aspas.
        is_single_line_candidate: Se True e o conteudo cabe em uma linha,
            mantem o formato de linha unica.

    Returns:
        Lista de linhas do bloco completo da docstring, com newlines.
    """
    # Tenta manter em uma linha se couber
    if is_single_line_candidate and len(new_inner) == 1:
        candidate = doc_indent + quotes + new_inner[0].strip() + quotes
        if len(candidate) <= MAX_LINE_LENGTH:
            return [candidate + "\n"]

    # Formato multi-linha canonico
    block = [doc_indent + quotes + "\n"]
    for ln in new_inner:
        block.append(ln + "\n")
    block.append(doc_indent + quotes + "\n")
    return block


# ---------------------------------------------------------------------------
# Processamento por node AST
# ---------------------------------------------------------------------------


def _reformat_node(source_lines: list[str], node: ast.Expr) -> list[str]:
    """
    Reformata a docstring de um node AST.

    Args:
        source_lines: Linhas completas do arquivo fonte.
        node: Node AST da docstring a set reformatada.

    Returns:
        Lista de linhas do arquivo com a docstring reformatada, ou a lista
        original se nenhuma mudanca foi necessaria.
    """
    start = node.lineno - 1
    end = node.end_lineno - 1

    first_line = source_lines[start]
    doc_indent = " " * (len(first_line) - len(first_line.lstrip()))

    raw_block = source_lines[start : end + 1]

    # ← FIX PRINCIPAL: pula o node inteiro se nenhuma linha viola o limit
    if _all_lines_fit(raw_block):
        return source_lines

    opening = raw_block[0].strip()
    if opening.startswith('"""'):
        quotes = '"""'
    elif opening.startswith("'''"):
        quotes = "'''"
    else:
        return source_lines

    is_single = start == end

    content_lines = _extract_content_lines(raw_block, doc_indent, quotes)
    parsed = _parse_lines(content_lines)
    classified = _classify(parsed)
    new_inner = _reformat_lines(classified, doc_indent)

    new_block = _build_block(new_inner, doc_indent, quotes, is_single)

    if new_block == raw_block:
        return source_lines

    return source_lines[:start] + new_block + source_lines[end + 1 :]


# ---------------------------------------------------------------------------
# Processamento de arquivo
# ---------------------------------------------------------------------------


def _find_nodes(source: str) -> list[ast.Expr]:
    """Retorna todos os nodes de docstring, de baixo para cima."""
    tree = ast.parse(source)
    nodes = []
    for node in ast.walk(tree):
        if isinstance(
            node,
            (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
        ):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                nodes.append(node.body[0])
    nodes.sort(key=lambda n: n.lineno, reverse=True)
    return nodes


def process_file(path: Path) -> bool:
    """
    Processa um arquivo Python, reformatando suas docstrings longas.

    Args:
        path: Caminho do arquivo Python a set processado.

    Returns:
        True se o arquivo foi modificado, False caso contrario.
    """
    source = path.read_text(encoding="utf-8")
    source_lines = source.splitlines(keepends=True)

    try:
        nodes = _find_nodes(source)
    except SyntaxError as exc:
        print(f"[fix-docstrings] SyntaxError em {path}: {exc}", file=sys.stderr)
        return False

    if not nodes:
        return False

    modified = source_lines[:]
    changed = False

    for node in nodes:
        new_lines = _reformat_node(modified, node)
        if new_lines is not modified:
            modified = new_lines
            changed = True

    if changed:
        path.write_text("".join(modified), encoding="utf-8")
        print(f"[fix-docstrings] Reformatado: {path}")

    return changed


def main() -> int:
    """Entry point do script."""
    if len(sys.argv) < 2:
        print("Uso: fix_docstring_line_length.py <arquivo.py> [...]", file=sys.stderr)
        return 1

    any_changed = False
    for arg in sys.argv[1:]:
        p = Path(arg)
        if not p.is_file():
            print(f"[fix-docstrings] Nao encontrado: {p}", file=sys.stderr)
            continue
        if process_file(p):
            any_changed = True

    return 1 if any_changed else 0


if __name__ == "__main__":
    sys.exit(main())
