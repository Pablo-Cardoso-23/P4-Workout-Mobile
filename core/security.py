import hashlib
import hmac
import ipaddress
import json
import re
from typing import Any
from urllib.parse import urlparse

MAX_URL_LENGTH = 2048
MAX_BACKUP_BYTES = 10 * 1024 * 1024

DOMINIOS_OFICIAIS_SUPLEMENTOS: frozenset[str] = frozenset(
    {
        "gsuplementos.com.br",
        "maxtitanium.com.br",
        "integralmedica.com.br",
        "darklabsuplementos.com.br",
        "duxnutrition.com",
        "oficialfarma.com.br",
        "mithoficial.com.br",
        "adaptogen.com.br",
        "blackskullusa.com.br",
        "probiotica.com.br",
    }
)

_PADRAO_HOSTNAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


def validar_url_externa_segura(url: str) -> str:
    """Valida que uma URL externa usa estritamente https:// com dominio publico seguro."""
    if not isinstance(url, str):
        raise ValueError("URL invalida: esperado texto.")

    limpa = url.strip()
    if not limpa:
        raise ValueError("URL externa vazia.")

    if len(limpa) > MAX_URL_LENGTH:
        raise ValueError(
            f"URL excede o tamanho maximo permitido ({MAX_URL_LENGTH} caracteres)."
        )

    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in limpa):
        raise ValueError(
            "URL contem espacos ou caracteres de controle nao permitidos."
        )

    parsed = urlparse(limpa)
    if parsed.scheme.lower() != "https":
        raise ValueError(
            "Protocolo nao permitido: apenas links com https:// sao aceitos."
        )

    if (
        parsed.username is not None
        or parsed.password is not None
        or "@" in (parsed.netloc or "")
    ):
        raise ValueError("URLs com credenciais embutidas nao sao permitidas.")

    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("Porta invalida na URL informada.") from exc

    host_raw = parsed.hostname
    if not host_raw:
        raise ValueError("Dominio ausente na URL.")

    host = host_raw.strip().lower().rstrip(".")
    if not host:
        raise ValueError("Dominio ausente na URL.")

    if (
        host == "localhost"
        or host.endswith(".localhost")
        or host.endswith(".local")
    ):
        raise ValueError("Enderecos locais (localhost) nao sao permitidos.")

    try:
        ipaddress.ip_address(host)
        eh_ip_literal = True
    except ValueError:
        eh_ip_literal = False

    if eh_ip_literal:
        raise ValueError("Enderecos IP literais nao sao permitidos.")

    if ".." in host or not _PADRAO_HOSTNAME.fullmatch(host):
        raise ValueError("Formato de dominio invalido na URL.")

    return limpa


def extrair_dominio_url(url: str) -> str:
    """Valida a URL e retorna o hostname normalizado em minusculas."""
    limpa = validar_url_externa_segura(url)
    parsed = urlparse(limpa)
    return (parsed.hostname or "").strip().lower().rstrip(".")


def eh_dominio_oficial_suplemento(
    url: str,
    allowlist: set[str] | frozenset[str] | None = None,
) -> bool:
    """Verifica correspondencia exata ou subdominio legitimo contra a allowlist."""
    try:
        host = extrair_dominio_url(url)
    except ValueError:
        return False

    lista_base = (
        allowlist if allowlist is not None else DOMINIOS_OFICIAIS_SUPLEMENTOS
    )
    dominios_validos = {
        d.strip().lower().lstrip(".").rstrip(".")
        for d in lista_base
        if isinstance(d, str) and d.strip()
    }
    return any(
        host == dom or host.endswith(f".{dom}") for dom in dominios_validos
    )


def calcular_checksum_payload(payload: dict[str, Any]) -> str:
    """Gera hash SHA-256 deterministico sobre um dicionario JSON."""
    if not isinstance(payload, dict):
        raise ValueError("Payload para checksum deve ser um dicionario.")
    canonico = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def verificar_checksum_payload(
    payload: dict[str, Any], checksum_esperado: str
) -> bool:
    """Compara o SHA-256 do payload em tempo constante via hmac.compare_digest."""
    if not isinstance(checksum_esperado, str) or not checksum_esperado.strip():
        return False
    calculado = calcular_checksum_payload(payload)
    return hmac.compare_digest(calculado, checksum_esperado.strip().lower())
