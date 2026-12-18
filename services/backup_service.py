from datetime import date, datetime
from decimal import Decimal
import json
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, delete, select
from sqlalchemy.schema import Column, Table

from core.database import Base, get_db_session
from models.cardio_models import SessaoCardio
from models.config_models import AppConfig
from models.nutrition_models import (
    CheckItemDiario,
    ItemChecklistNutri,
    LojaSuplemento,
    MetaNutricional,
    RegistroBiometria,
    RegistroDiarioNutri,
    SuplementoEstoque,
)
from models.workout_models import (
    Exercicio,
    Ficha,
    FichaExercicio,
    SerieExecutada,
    SessaoTreino,
)

SCHEMA_VERSION = "1.5"

MODELOS_BACKUP = (
    AppConfig,
    Exercicio,
    Ficha,
    ItemChecklistNutri,
    LojaSuplemento,
    MetaNutricional,
    RegistroBiometria,
    RegistroDiarioNutri,
    SessaoCardio,
    CheckItemDiario,
    FichaExercicio,
    SessaoTreino,
    SuplementoEstoque,
    SerieExecutada,
)

TABELAS_BACKUP: tuple[Table, ...] = tuple(m.__table__ for m in MODELOS_BACKUP)
TABELAS_OBRIGATORIAS = frozenset(
    {
        "app_config",
        "exercicios",
        "fichas",
        "ficha_exercicios",
        "sessoes_treino",
        "series_executadas",
        "sessoes_cardio",
    }
)


def _serializar_valor(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def _desserializar_valor(coluna: Column[Any], valor: Any) -> Any:
    if valor is None:
        if not coluna.nullable and coluna.default is None:
            raise ValueError(
                f"Coluna obrigatoria '{coluna.table.name}.{coluna.name}' recebeu valor nulo."
            )
        return None

    tipo = coluna.type
    if isinstance(tipo, DateTime):
        if isinstance(valor, datetime):
            return valor
        if isinstance(valor, str):
            try:
                return datetime.fromisoformat(valor)
            except ValueError as exc:
                raise ValueError(
                    f"Data/hora invalida em '{coluna.table.name}.{coluna.name}': {valor}"
                ) from exc
        raise ValueError(
            f"Tipo invalido para data/hora em '{coluna.table.name}.{coluna.name}'."
        )

    if isinstance(tipo, Date):
        if isinstance(valor, date) and not isinstance(valor, datetime):
            return valor
        if isinstance(valor, str):
            try:
                return date.fromisoformat(valor[:10])
            except ValueError as exc:
                raise ValueError(
                    f"Data invalida em '{coluna.table.name}.{coluna.name}': {valor}"
                ) from exc
        raise ValueError(
            f"Tipo invalido para data em '{coluna.table.name}.{coluna.name}'."
        )

    if isinstance(tipo, Boolean):
        if isinstance(valor, bool):
            return valor
        if isinstance(valor, int):
            return bool(valor)
        raise ValueError(
            f"Valor booleano invalido em '{coluna.table.name}.{coluna.name}'."
        )

    if isinstance(tipo, Integer):
        if isinstance(valor, bool):
            raise ValueError(
                f"Valor inteiro invalido em '{coluna.table.name}.{coluna.name}'."
            )
        try:
            return int(valor)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Valor inteiro invalido em '{coluna.table.name}.{coluna.name}': {valor}"
            ) from exc

    if isinstance(tipo, Float):
        if isinstance(valor, bool):
            raise ValueError(
                f"Valor numerico invalido em '{coluna.table.name}.{coluna.name}'."
            )
        try:
            return float(valor)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Valor numerico invalido em '{coluna.table.name}.{coluna.name}': {valor}"
            ) from exc

    return str(valor) if not isinstance(valor, str) else valor


def exportar_backup_json() -> str:
    """Serializa todas as tabelas do SQLite local em JSON UTF-8 indentado com metadados."""
    dados_tabelas: dict[str, list[dict[str, Any]]] = {}

    with get_db_session() as session:
        for tabela in TABELAS_BACKUP:
            pk_cols = list(tabela.primary_key.columns)
            stmt = select(tabela).order_by(*pk_cols) if pk_cols else select(tabela)
            linhas = session.execute(stmt).mappings().all()
            dados_tabelas[tabela.name] = [
                {col: _serializar_valor(val) for col, val in linha.items()}
                for linha in linhas
            ]

    payload = {
        "schema_version": SCHEMA_VERSION,
        "exported_at": datetime.now().isoformat(),
        "tables": dados_tabelas,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def importar_backup_json(conteudo_json: str) -> dict[str, int]:
    """Valida o JSON e restaura todas as tabelas em uma transacao unica e atomica."""
    if not isinstance(conteudo_json, str) or not conteudo_json.strip():
        raise ValueError("O arquivo de backup esta vazio ou ilegivel.")

    try:
        payload = json.loads(conteudo_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Arquivo de backup nao e um JSON valido: {exc.msg}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Estrutura de backup invalida: esperado objeto JSON na raiz.")

    for chave_topo in ("schema_version", "exported_at", "tables"):
        if chave_topo not in payload:
            raise ValueError(
                f"Estrutura de backup invalida: chave obrigatoria '{chave_topo}' ausente."
            )

    tabelas_raw = payload["tables"]
    if not isinstance(tabelas_raw, dict):
        raise ValueError("Estrutura de backup invalida: 'tables' deve ser um objeto.")

    ausentes = sorted(TABELAS_OBRIGATORIAS - set(tabelas_raw.keys()))
    if ausentes:
        raise ValueError(
            "Backup incompleto. Tabelas obrigatorias ausentes: "
            + ", ".join(ausentes)
        )

    registros_preparados: dict[str, list[dict[str, Any]]] = {}
    for tabela in TABELAS_BACKUP:
        nome = tabela.name
        lista_raw = tabelas_raw.get(nome, [])
        if not isinstance(lista_raw, list):
            raise ValueError(
                f"Formato invalido para a tabela '{nome}': esperado uma lista de registros."
            )

        linhas_convertidas: list[dict[str, Any]] = []
        for idx, item in enumerate(lista_raw):
            if not isinstance(item, dict):
                raise ValueError(
                    f"Registro invalido na tabela '{nome}' (indice {idx}): esperado objeto."
                )
            linha_ok: dict[str, Any] = {}
            for col in tabela.columns:
                if col.name in item:
                    linha_ok[col.name] = _desserializar_valor(col, item[col.name])
                elif not col.nullable and col.default is None and col.server_default is None:
                    raise ValueError(
                        f"Campo obrigatorio '{nome}.{col.name}' ausente no registro {idx}."
                    )
            linhas_convertidas.append(linha_ok)
        registros_preparados[nome] = linhas_convertidas

    _ = Base.metadata
    resumo: dict[str, int] = {}

    with get_db_session() as session:
        for tabela in reversed(TABELAS_BACKUP):
            session.execute(delete(tabela))
        session.flush()

        for tabela in TABELAS_BACKUP:
            linhas = registros_preparados[tabela.name]
            if linhas:
                session.execute(tabela.insert(), linhas)
            resumo[tabela.name] = len(linhas)
        session.flush()

    return resumo
