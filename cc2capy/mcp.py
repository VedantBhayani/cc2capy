"""Project MCP servers (.mcp.json)."""

from __future__ import annotations

import copy
import json
import re

from .model import MANUAL, Item, Project, Result

VAR_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-[^}]*)?\}")
SECRET_NAME = re.compile(r"(?i)(key|token|secret|password|passwd|auth|credential|cookie|session)")
SECRET_ARG = re.compile(r"(?i)^(--?[\w-]*(?:key|token|secret|password)[\w-]*=)(.+)$")
# A URL that carries its own password: postgres://user:pass@host/db. The key name says nothing useful.
URL_CREDENTIAL = re.compile(r"^[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@", re.IGNORECASE)


def convert(project: Project, result: Result) -> None:
    path = project.project_dir / ".mcp.json"
    if not path.is_file():
        return
    source = project.rel(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        result.add(Item("55", MANUAL, source, ".mcp.json could not be read", reason=f"Invalid JSON: {error}."))
        return
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not servers:
        return
    cleaned: dict[str, dict] = {}
    for name, server in servers.items():
        if not isinstance(server, dict):
            continue
        variables = sorted(set(VAR_REF.findall(json.dumps(server))))
        entry, redacted = _redact(name, server, set(variables))
        cleaned[name] = entry
        notes = []
        if server.get("command"):
            notes.append("STDIO server: it runs on the Capy cloud machine, so its command must be installed there "
                         "(project Setup). On a paired device, Capy uses remote servers only.")
        if variables:
            notes.append("Capy doesn't expand ${VAR} references. Enter these values in the import form: "
                         + ", ".join(f"`{v}`" for v in variables) + ".")
        if redacted:
            notes.append("Literal credentials were not copied. Enter the real values in the import form for: "
                         + ", ".join(f"`{field}` (placeholder `{placeholder}`)" for field, placeholder in redacted) + ".")
        result.add(Item("55", MANUAL, source, f"MCP server {name}",
                        reason="Add it in Capy under Settings → MCP & plugins → Add → Advanced, by pasting "
                        "mcp-import.json. It isn't put in the plugin, because Capy skips plugin servers that "
                        "hardcode credentials.", notes=notes, outputs=["mcp-import.json"]))
    result.mcp_import = {"mcpServers": cleaned}


def _redact(name: str, server: dict, taken: set[str]) -> tuple[dict, list[tuple[str, str]]]:
    entry = copy.deepcopy(server)
    redacted: list[tuple[str, str]] = []

    def placeholder_for(key: str) -> str:
        base = _placeholder(name, key)
        candidate = base
        while candidate in taken:
            candidate += "_VALUE"
        taken.add(candidate)
        return candidate

    for section in ("headers", "env"):
        values = entry.get(section)
        if not isinstance(values, dict):
            continue
        for key, value in list(values.items()):
            if not isinstance(value, str) or VAR_REF.fullmatch(value.strip()) or value.strip() == "":
                continue
            literal = VAR_REF.sub("", value).strip()
            if URL_CREDENTIAL.match(literal):
                placeholder = placeholder_for(key)
                values[key] = "${" + placeholder + "}"
                redacted.append((f"{section}.{key}", placeholder))
            elif SECRET_NAME.search(key) and literal not in ("", "Bearer"):
                placeholder = placeholder_for(key)
                prefix = re.match(r"^(Bearer\s+)?", value).group(1) or ""
                values[key] = "${" + placeholder + "}" if section == "env" else prefix + "${" + placeholder + "}"
                redacted.append((f"{section}.{key}", placeholder))
    args = entry.get("args")
    if isinstance(args, list):
        for index, arg in enumerate(args):
            m = SECRET_ARG.match(str(arg))
            if m and not VAR_REF.fullmatch(m.group(2)):
                placeholder = placeholder_for(m.group(1).strip("-="))
                args[index] = m.group(1) + "${" + placeholder + "}"
                redacted.append((f"args[{index}]", placeholder))
            elif isinstance(arg, str) and URL_CREDENTIAL.match(arg.strip()):
                placeholder = placeholder_for("url")
                args[index] = "${" + placeholder + "}"
                redacted.append((f"args[{index}]", placeholder))
    return entry, redacted


def _placeholder(server: str, key: str) -> str:
    server_part = re.sub(r"[^A-Z0-9]+", "_", server.upper()).strip("_")
    key_part = re.sub(r"[^A-Z0-9]+", "_", key.upper()).strip("_")
    return key_part if key_part.startswith(server_part + "_") else f"{server_part}_{key_part}"
