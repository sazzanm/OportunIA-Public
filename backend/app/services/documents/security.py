from __future__ import annotations

import io
import ipaddress
import os
import re
import socket
import unicodedata
import uuid
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import PROJECT_ROOT

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".docx", ".xlsx", ".csv", ".txt"})
MAX_DOCUMENT_BYTES: int = 20 * 1024 * 1024  # 20 MB
MAX_ZIP_UNCOMPRESSED_BYTES: int = 100 * 1024 * 1024
ALLOWED_OFFICIAL_DOMAINS: tuple[str, ...] = ("mercadopublico.cl", "chilecompra.cl")

MIME_BY_EXTENSION: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".txt": "text/plain",
}

BLOCKED_BINARY_PREFIXES: tuple[bytes, ...] = (
    b"MZ",  # PE/DOS executable (.exe, .dll)
    b"\x7fELF",  # ELF binary
    b"#!",  # Script shebang
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",  # Legacy OLE2 binary (.doc/.xls with macros)
)


class DocumentSecurityError(ValueError):
    """Error de validación de seguridad documental o protección SSRF."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_docs_root() -> Path:
    """Retorna el directorio raíz seguro para almacenamiento documental."""
    override = os.environ.get("OPORTUNIA_DOCS_DIR", "").strip()
    root = Path(override) if override else (PROJECT_ROOT / "data" / "documents")
    resolved = root.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def sanitize_filename(filename: str) -> str:
    """Normaliza el nombre de archivo eliminando rutas, traversal y caracteres inseguros."""
    if not filename or "\x00" in filename:
        raise DocumentSecurityError("Nombre de archivo inválido.")

    # Extrae solo el segmento final tanto para rutas POSIX como Windows
    parts = [p for p in re.split(r"[/\\]+", filename.strip()) if p and p not in (".", "..")]
    raw_name = parts[-1] if parts else ""
    if not raw_name:
        raise DocumentSecurityError("Nombre de archivo vacío.")

    dot_idx = raw_name.rfind(".")
    if dot_idx > 0:
        raw_stem = raw_name[:dot_idx]
        raw_ext = raw_name[dot_idx:].lower()
    else:
        raw_stem = raw_name
        raw_ext = ""

    normalized_stem = unicodedata.normalize("NFKD", raw_stem).encode("ascii", "ignore").decode("ascii")
    clean_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", normalized_stem)
    clean_stem = clean_stem.replace("..", "_").strip("._-")
    if not clean_stem:
        clean_stem = "documento"
    clean_stem = clean_stem[:120]

    clean_ext = re.sub(r"[^a-z0-9.]", "", raw_ext)
    return f"{clean_stem}{clean_ext}"


def validate_upload_filename(filename: str | None) -> tuple[str, str]:
    """Valida nombre, ausencia de path traversal y extensión permitida."""
    if not filename or not filename.strip():
        raise DocumentSecurityError("Debe especificar un nombre de archivo.")

    raw = filename.strip()
    if "\x00" in raw or ".." in raw or "/" in raw or "\\" in raw:
        raise DocumentSecurityError("Nombre de archivo inválido: path traversal no permitido.")
    if PureWindowsPath(raw).is_absolute() or PurePosixPath(raw).is_absolute() or ":" in raw:
        raise DocumentSecurityError("Nombre de archivo inválido: rutas absolutas no permitidas.")

    safe_name = sanitize_filename(raw)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentSecurityError(
            f"Extensión '{ext or 'sin extensión'}' no permitida. "
            f"Extensiones válidas: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )
    return safe_name, ext


def validate_file_size(size_bytes: int) -> None:
    """Valida límites de tamaño de archivo (1 byte a 20 MB)."""
    if size_bytes <= 0:
        raise DocumentSecurityError("El archivo está vacío.")
    if size_bytes > MAX_DOCUMENT_BYTES:
        raise DocumentSecurityError(
            f"El archivo excede el tamaño máximo permitido de {MAX_DOCUMENT_BYTES // (1024 * 1024)} MB."
        )


def resolve_safe_document_path(relative_or_name: str, docs_root: Path | None = None) -> Path:
    """Resuelve una ruta dentro de get_docs_root() validando is_relative_to."""
    if not relative_or_name or "\x00" in relative_or_name:
        raise DocumentSecurityError("Ruta documental inválida.")
    candidate_input = Path(relative_or_name)
    if candidate_input.is_absolute() or ".." in candidate_input.parts:
        raise DocumentSecurityError("Path traversal detectado en ruta documental.")

    root = (docs_root or get_docs_root()).resolve()
    resolved = (root / candidate_input).resolve()
    if not resolved.is_relative_to(root):
        raise DocumentSecurityError("La ruta resuelta escapa del directorio seguro de documentos.")
    return resolved


def validate_stored_path_in_docs_root(stored_path: str | Path, docs_root: Path | None = None) -> Path:
    """Verifica que una ruta persistida en BD pertenezca al directorio seguro."""
    if not stored_path:
        raise DocumentSecurityError("El documento no tiene ruta local registrada.")
    root = (docs_root or get_docs_root()).resolve()
    raw_path = Path(stored_path)
    resolved = raw_path.resolve() if raw_path.is_absolute() else (root / raw_path).resolve()
    if not resolved.is_relative_to(root):
        raise DocumentSecurityError("Acceso denegado: ruta fuera del almacenamiento documental.")
    return resolved


def _check_not_executable_magic(data: bytes) -> None:
    for prefix in BLOCKED_BINARY_PREFIXES:
        if data.startswith(prefix):
            raise DocumentSecurityError("Tipo de archivo binario o ejecutable rechazado por seguridad.")


def _validate_pdf_bytes(data: bytes) -> None:
    _check_not_executable_magic(data)
    head = data[:1024].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith(b"%PDF-"):
        raise DocumentSecurityError("Cabecera inválida: el archivo .pdf no posee firma %PDF- válida.")


def _validate_ooxml_bytes(data: bytes, ext: str) -> None:
    _check_not_executable_magic(data)
    if not data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        raise DocumentSecurityError(f"Cabecera inválida: el archivo {ext} no es un contenedor ZIP/OOXML válido.")

    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            infos = zf.infolist()
            total_uncompressed = sum(info.file_size for info in infos)
            if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise DocumentSecurityError("Archivo comprimido excede el límite seguro de expansión.")

            names_lower = [info.filename.lower().replace("\\", "/") for info in infos]
            for name in names_lower:
                if ".." in name.split("/") or name.startswith("/"):
                    raise DocumentSecurityError("Archivo OOXML contiene rutas internas inseguras.")
                if name.endswith("vbaproject.bin") or "/vbaproject.bin" in name or "vbadata.xml" in name:
                    raise DocumentSecurityError(
                        "Archivo rechazado explícitamente por contener macros VBA (vbaProject.bin)."
                    )

            if "[content_types].xml" not in names_lower:
                raise DocumentSecurityError(f"Estructura OOXML inválida para {ext}: falta [Content_Types].xml.")

            if ext == ".docx" and not any(n.startswith("word/") for n in names_lower):
                raise DocumentSecurityError("Estructura OOXML inválida: no corresponde a un documento .docx.")
            if ext == ".xlsx" and not any(n.startswith("xl/") for n in names_lower):
                raise DocumentSecurityError("Estructura OOXML inválida: no corresponde a una planilla .xlsx.")
    except zipfile.BadZipFile as exc:
        raise DocumentSecurityError(f"El archivo {ext} está corrupto o no es un ZIP válido.") from exc


def _validate_text_bytes(data: bytes, ext: str) -> None:
    _check_not_executable_magic(data)
    if data.startswith((b"%PDF-", b"PK\x03\x04", b"PK\x05\x06")):
        raise DocumentSecurityError(f"Contenido binario inesperado para archivo de texto {ext}.")
    if b"\x00" in data[:8192]:
        raise DocumentSecurityError(f"Archivo {ext} contiene bytes nulos no permitidos en texto plano.")

    decoded: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            decoded = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise DocumentSecurityError(f"No fue posible decodificar el archivo {ext} como texto válido.")


def validate_document_content(data: bytes, ext: str) -> str:
    """Valida tamaño, magic bytes, rechazo de ejecutables/macros VBA y retorna MIME type."""
    validate_file_size(len(data))
    ext_lower = ext.lower()
    if ext_lower not in ALLOWED_EXTENSIONS:
        raise DocumentSecurityError(f"Extensión '{ext_lower}' no permitida.")

    if ext_lower == ".pdf":
        _validate_pdf_bytes(data)
    elif ext_lower in (".docx", ".xlsx"):
        _validate_ooxml_bytes(data, ext_lower)
    elif ext_lower in (".csv", ".txt"):
        _validate_text_bytes(data, ext_lower)

    return MIME_BY_EXTENSION[ext_lower]


def save_document_bytes(
    data: bytes,
    sanitized_filename: str,
    *,
    docs_root: Path | None = None,
) -> Path:
    """Almacena bytes validados en almacenamiento seguro con prefijo UUID."""
    root = (docs_root or get_docs_root()).resolve()
    unique_name = f"{uuid.uuid4().hex}_{sanitized_filename}"
    target = resolve_safe_document_path(unique_name, docs_root=root)
    target.write_bytes(data)
    return target


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def _is_allowed_official_domain(hostname: str) -> bool:
    host = hostname.rstrip(".").lower()
    for domain in ALLOWED_OFFICIAL_DOMAINS:
        if host == domain or host.endswith(f".{domain}"):
            return True
    return False


def validate_official_download_url(url: str, *, resolve_dns: bool = True) -> str:
    """Valida URL oficial contra ataques SSRF (HTTPS, dominio oficial, sin IPs privadas ni credenciales)."""
    if not url or not isinstance(url, str):
        raise DocumentSecurityError("Debe proporcionar una URL oficial válida.")

    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise DocumentSecurityError("Solo se permiten descargas oficiales mediante HTTPS.")

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise DocumentSecurityError("URL rechazada: no se permiten credenciales embebidas.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise DocumentSecurityError("URL inválida: sin hostname.")

    if parsed.port not in (None, 443):
        raise DocumentSecurityError("Puerto no permitido para descarga oficial (solo 443).")

    # Bloqueo directo de literales IP (v4/v6) y hosts locales
    if hostname in ("localhost",) or hostname.endswith((".localhost", ".local", ".internal")):
        raise DocumentSecurityError("URL bloqueada por protección SSRF (host local).")

    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_blocked_ip(ip_literal):
            raise DocumentSecurityError("URL bloqueada por protección SSRF (IP privada/loopback/link-local).")
        raise DocumentSecurityError("URL rechazada: no se permiten direcciones IP directas.")

    if not _is_allowed_official_domain(hostname):
        raise DocumentSecurityError(
            "Dominio no autorizado para descarga oficial. Permitidos: mercadopublico.cl y chilecompra.cl."
        )

    if resolve_dns:
        try:
            addr_infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        except socket.gaierror:
            addr_infos = []

        for info in addr_infos:
            raw_ip = info[4][0]
            # Eliminar scope_id en IPv6 link-local (ej: fe80::1%eth0)
            clean_ip = raw_ip.split("%", 1)[0]
            try:
                resolved_ip = ipaddress.ip_address(clean_ip)
            except ValueError:
                continue
            if _is_blocked_ip(resolved_ip):
                raise DocumentSecurityError(
                    "Descarga bloqueada por protección SSRF: el dominio resuelve a una IP no pública."
                )

    return cleaned


def download_official_document_bytes(
    url: str,
    *,
    transport: httpx.BaseTransport | None = None,
    timeout_seconds: float = 15.0,
    max_redirects: int = 5,
) -> tuple[bytes, str, str]:
    """Descarga un documento oficial validando SSRF en la URL inicial y en cada redirección."""
    current_url = validate_official_download_url(url, resolve_dns=(transport is None))
    visited: set[str] = set()

    with httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        for _ in range(max_redirects + 1):
            if current_url in visited:
                raise DocumentSecurityError("Bucle de redirecciones detectado al descargar documento oficial.")
            visited.add(current_url)

            response = client.get(current_url)
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise DocumentSecurityError("Redirección sin cabecera Location.")
                next_url = urljoin(current_url, location)
                current_url = validate_official_download_url(next_url, resolve_dns=(transport is None))
                continue

            if response.status_code >= 400:
                raise DocumentSecurityError(
                    f"El servidor oficial respondió con error HTTP {response.status_code}."
                )

            content_length = response.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > MAX_DOCUMENT_BYTES:
                raise DocumentSecurityError("El documento remoto excede el límite máximo de 20 MB.")

            data = response.content
            validate_file_size(len(data))

            # Inferir nombre sugerido desde Content-Disposition o URL
            disposition = response.headers.get("content-disposition", "")
            suggested_name = ""
            match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disposition, re.IGNORECASE)
            if match:
                suggested_name = match.group(1).strip()
            if not suggested_name:
                suggested_name = Path(urlparse(current_url).path).name or "documento.pdf"

            return data, suggested_name, current_url

    raise DocumentSecurityError("Se excedió el límite máximo de redirecciones permitidas.")
