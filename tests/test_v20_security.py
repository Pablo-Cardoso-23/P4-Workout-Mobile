import json

import pytest

from core.security import (
    MAX_BACKUP_BYTES,
    MAX_URL_LENGTH,
    calcular_checksum_payload,
    eh_dominio_oficial_suplemento,
    validar_url_externa_segura,
)
from models.config_models import get_config, set_config
from services.backup_service import exportar_backup_json, importar_backup_json
from services.nutrition_service import criar_loja_suplemento
from services.workout_service import (
    atualizar_nota_exercicio,
    criar_exercicio,
    listar_exercicios,
)


def test_validar_url_externa_segura_aceita_https_valido() -> None:
    url = "  https://www.gsuplementos.com.br/creatina-monohidratada  "
    assert (
        validar_url_externa_segura(url)
        == "https://www.gsuplementos.com.br/creatina-monohidratada"
    )


@pytest.mark.parametrize(
    "url_insegura",
    [
        "",
        "   ",
        "http://www.gsuplementos.com.br",
        "javascript:alert(1)",
        "JAVASCRIPT:alert(document.cookie)",
        "file:///etc/passwd",
        "intent://scan/#Intent;scheme=zxing;end",
        "content://com.android.providers.downloads/all_downloads",
        "data:text/html,<script>alert(1)</script>",
        "https://admin:senha@www.gsuplementos.com.br",
        "https://usuario@www.gsuplementos.com.br",
        "https://localhost/painel",
        "https://api.localhost:8443/teste",
        "https://127.0.0.1/admin",
        "https://192.168.1.10/config",
        "https://[::1]/admin",
        "https://www.gsuplementos.com.br/item\r\nSet-Cookie:evil=1",
        "https://www.gsuplementos.com.br/com espaco",
        "https://www.gsuplementos.com.br/" + ("a" * MAX_URL_LENGTH),
    ],
)
def test_validar_url_externa_segura_rejeita_vetores_perigosos(
    url_insegura: str,
) -> None:
    with pytest.raises(ValueError):
        validar_url_externa_segura(url_insegura)


def test_eh_dominio_oficial_suplemento_anti_spoofing() -> None:
    assert eh_dominio_oficial_suplemento("https://gsuplementos.com.br") is True
    assert (
        eh_dominio_oficial_suplemento(
            "https://loja.gsuplementos.com.br/whey-protein"
        )
        is True
    )
    assert (
        eh_dominio_oficial_suplemento(
            "https://gsuplementos.com.br.evil.com/phishing"
        )
        is False
    )
    assert (
        eh_dominio_oficial_suplemento("https://fakegsuplementos.com.br")
        is False
    )
    assert (
        eh_dominio_oficial_suplemento("http://www.gsuplementos.com.br")
        is False
    )


def test_criar_loja_suplemento_bloqueia_urls_inseguras() -> None:
    loja = criar_loja_suplemento("Oficial Farma", "oficialfarma.com.br")
    assert loja.url == "https://oficialfarma.com.br"

    for url_ruim in (
        "http://loja.com.br",
        "javascript:alert(1)",
        "https://127.0.0.1",
        "https://localhost",
    ):
        with pytest.raises(ValueError):
            criar_loja_suplemento("Loja Maliciosa", url_ruim)


def test_backup_checksum_roundtrip_e_deteccao_adulteracao() -> None:
    ex_protegido = criar_exercicio("Remada Protegida", "Costas", "Barra")
    set_config("theme_mode", "dark")

    exportado = exportar_backup_json()
    payload = json.loads(exportado)
    assert "checksum_sha256" in payload
    sem_hash = {k: v for k, v in payload.items() if k != "checksum_sha256"}
    assert payload["checksum_sha256"] == calcular_checksum_payload(sem_hash)

    # Adulterar 1 unico campo no JSON exportado dispara ValueError e preserva o banco
    adulterado = json.loads(exportado)
    adulterado["tables"]["app_config"][0]["valor"] = "light"
    with pytest.raises(ValueError, match="Integridade invalida"):
        importar_backup_json(json.dumps(adulterado))

    assert get_config("theme_mode") == "dark"
    assert any(e.id == ex_protegido.id for e in listar_exercicios())

    # Roundtrip integro funciona normalmente
    set_config("theme_mode", "light")
    importar_backup_json(exportado)
    assert get_config("theme_mode") == "dark"


def test_backup_legado_sem_checksum_continua_aceito() -> None:
    set_config("theme_mode", "light")
    legado = json.loads(exportar_backup_json())
    legado.pop("checksum_sha256", None)

    set_config("theme_mode", "dark")
    importar_backup_json(json.dumps(legado))
    assert get_config("theme_mode") == "light"


def test_backup_rejeita_acima_10mb_nan_infinity_recursao_e_url_perigosa() -> None:
    # 1. Acima de 10 MB
    gigante = '{"a":"' + ("x" * (MAX_BACKUP_BYTES + 64)) + '"}'
    with pytest.raises(ValueError, match="10 MB"):
        importar_backup_json(gigante)

    # 2. Bytes invalidos UTF-8
    with pytest.raises(ValueError, match="UTF-8"):
        importar_backup_json(b"\xff\xfe\x00\x01")

    # 3. Constantes JSON NaN / Infinity / -Infinity
    for constante in ("NaN", "Infinity", "-Infinity"):
        raw = f'{{"schema_version":"1.5","exported_at":"2026-12-20","val":{constante},"tables":{{}}}}'
        with pytest.raises(ValueError):
            importar_backup_json(raw)

    # 4. Aninhamento excessivo (RecursionError convertido em ValueError)
    profundo = "[" * 3000 + "]" * 3000
    with pytest.raises(ValueError):
        importar_backup_json(profundo)

    # 5. Loja de suplemento com URL perigosa dentro do backup
    payload_url_ruim = json.loads(exportar_backup_json())
    payload_url_ruim.pop("checksum_sha256", None)
    payload_url_ruim["tables"]["lojas_suplementos"] = [
        {
            "id": 1,
            "nome": "Maliciosa",
            "url": "javascript:alert(1)",
            "ativa": True,
        }
    ]
    with pytest.raises(ValueError):
        importar_backup_json(json.dumps(payload_url_ruim))


def test_payloads_sqli_e_xss_tratados_literalmente() -> None:
    nome_sqli = "Supino ' OR 1=1 --"
    nota_xss = "<script>alert(1)</script> & \"DROP TABLE exercicios;\""

    ex = criar_exercicio(nome_sqli, "Peito", "Barra")
    atualizar_nota_exercicio(ex.id, nota_xss)

    backup = exportar_backup_json()
    atualizar_nota_exercicio(ex.id, "nota limpa")

    importar_backup_json(backup)
    restaurado = next(item for item in listar_exercicios() if item.id == ex.id)
    assert restaurado.nome == nome_sqli
    assert restaurado.nota_fixa == nota_xss
