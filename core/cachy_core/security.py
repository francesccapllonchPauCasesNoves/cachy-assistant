import os
from pathlib import Path
from typing import Iterable, List

class SecurityError(PermissionError):
    """Excepción lanzada cuando una ruta o acción viola la política de seguridad."""

HARD_EXCLUDES = {
    ".ssh",
    ".gnupg",
    ".env",
    ".netrc",
    ".aws",
    ".kube",
    "id_rsa",
    "id_ed25519",
}

class SecurityPolicy:
    def __init__(self, allowed_roots: Iterable[Path] | None = None):
        if allowed_roots is None:
            default_root = Path.home() / "cachy-assistant" / "safe_work"
            allowed_roots = [default_root]
        self.allowed_roots: List[Path] = [Path(p).expanduser().resolve() for p in allowed_roots]

    def _contains_symlink(self, path: Path) -> bool:
        current = path
        while True:
            if current.is_symlink():
                return True
            if current.parent == current:
                break
            current = current.parent
        return False

    def validate_path(self, raw_path: str | Path) -> Path:
        raw = Path(os.path.expanduser(str(raw_path).strip()))
        if not raw.is_absolute():
            raw = self.allowed_roots[0] / raw

        # Bloquear symlinks antes de resolver
        if self._contains_symlink(raw):
            raise SecurityError(f"Bloqueado: enlace simbólico no permitido ({raw})")

        resolved = raw.resolve()

        # Comprobar exclusiones duras en cualquier parte de la ruta
        for part in resolved.parts:
            if part in HARD_EXCLUDES or part.startswith(".env."):
                raise SecurityError(f"Bloqueado: ruta sensible excluida ({part})")

        # Comprobar lista blanca
        if not any(resolved == root or root in resolved.parents for root in self.allowed_roots):
            roots_str = ", ".join(str(r) for r in self.allowed_roots)
            raise SecurityError(f"Bloqueado: {resolved} está fuera de la lista blanca ({roots_str})")

        return resolved
