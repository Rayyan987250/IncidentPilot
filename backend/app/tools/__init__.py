"""Diagnostic tool package. Import submodules directly to avoid cycles."""

__all__ = ["execute_named", "execute_tool", "list_tools"]


def __getattr__(name: str):
    if name in {"execute_named", "execute_tool"}:
        from app.tools.execute import execute_named, execute_tool

        return {"execute_named": execute_named, "execute_tool": execute_tool}[name]
    if name == "list_tools":
        from app.tools.registry import list_tools

        return list_tools
    raise AttributeError(name)
