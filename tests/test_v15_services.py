from datetime import date, datetime, timedelta
import json

import pytest
from sqlalchemy.exc import IntegrityError

from core.database import get_db_session
from models.config_models import get_config, set_config
from models.workout_models import SessaoTreino
from services.analytics_service import obter_volume_semanal_por_musculo
from services.backup_service import (
    TABELAS_BACKUP,
    exportar_backup_json,
    importar_backup_json,
)
from services.cardio_service import listar_sessoes_cardio, registrar_sessao_cardio
from services.nutrition_service import adicionar_agua, obter_ou_criar_dia
from services.workout_service import (
    atualizar_nota_exercicio,
    criar_exercicio,
    criar_ficha,
    finalizar_sessao,
    iniciar_sessao,
    listar_exercicios,
    registrar_serie,
    verificar_recorde_serie,
)


def _obter_exercicio_por_termo(termo: str):
    return next(ex for ex in listar_exercicios() if termo in ex.nome)


# --- Configuracao e Tema (app_config) ---


def test_app_config_tema_padrao_e_persistencia() -> None:
    assert get_config("theme_mode") == "system"
    assert get_config("chave_inexistente", "fallback") == "fallback"

    for modo in ("dark", "light", "system"):
        set_config("theme_mode", modo)
        assert get_config("theme_mode") == modo


# --- Notas Fixas (atualizar_nota_exercicio) ---


def test_atualizar_nota_exercicio_strip_update_e_limpeza() -> None:
    supino = _obter_exercicio_por_termo("Supino Reto")
    assert supino.nota_fixa is None

    atualizar_nota_exercicio(supino.id, "  Banco no furo 3  ")
    lido = _obter_exercicio_por_termo("Supino Reto")
    assert lido.nota_fixa == "Banco no furo 3"

    atualizar_nota_exercicio(supino.id, "Pegada fechada")
    atualizado = _obter_exercicio_por_termo("Supino Reto")
    assert atualizado.nota_fixa == "Pegada fechada"

    atualizar_nota_exercicio(supino.id, "   ")
    limpo = _obter_exercicio_por_termo("Supino Reto")
    assert limpo.nota_fixa is None

    atualizar_nota_exercicio(supino.id, "Nova nota")
    atualizar_nota_exercicio(supino.id, "")
    limpo_vazio = _obter_exercicio_por_termo("Supino Reto")
    assert limpo_vazio.nota_fixa is None


def test_atualizar_nota_exercicio_inexistente() -> None:
    with pytest.raises(ValueError):
        atualizar_nota_exercicio(999999, "Teste")


# --- Deteccao de Recorde Pessoal (verificar_recorde_serie) ---


def test_verificar_recorde_primeiro_registro_sem_falso_pr() -> None:
    supino = _obter_exercicio_por_termo("Supino Reto")
    sessao = iniciar_sessao(None)
    sr = registrar_serie(sessao.id, supino.id, 1, 80.0, 8, 2, "W")

    res = verificar_recorde_serie(supino.id, 80.0, 8, serie_atual_id=sr.id)
    assert res["eh_pr_carga"] is False
    assert res["eh_pr_1rm"] is False
    assert res["carga_anterior_max"] == 0.0
    assert res["um_rm_anterior_max"] == 0.0


def test_verificar_recorde_carga_e_1rm_epley() -> None:
    supino = _obter_exercicio_por_termo("Supino Reto")
    s1 = iniciar_sessao(None)
    registrar_serie(s1.id, supino.id, 1, 80.0, 8, 2, "W")
    finalizar_sessao(s1.id)

    # Mesmo peso, mais reps -> PR de 1RM apenas
    res_1rm = verificar_recorde_serie(supino.id, 80.0, 10)
    assert res_1rm["eh_pr_carga"] is False
    assert res_1rm["eh_pr_1rm"] is True
    assert res_1rm["carga_anterior_max"] == 80.0
    assert res_1rm["um_rm_atual"] == round(80.0 * (1.0 + 10.0 / 30.0), 2)

    # Peso menor com muitas reps superando 1RM -> PR de 1RM apenas
    res_menor_carga_maior_1rm = verificar_recorde_serie(supino.id, 75.0, 15)
    assert res_menor_carga_maior_1rm["eh_pr_carga"] is False
    assert res_menor_carga_maior_1rm["eh_pr_1rm"] is True

    # Peso maior -> PR de carga e 1RM
    res_carga = verificar_recorde_serie(supino.id, 90.0, 6)
    assert res_carga["eh_pr_carga"] is True
    assert res_carga["eh_pr_1rm"] is True
    assert res_carga["carga_anterior_max"] == 80.0


def test_verificar_recorde_ignora_aquecimento_valores_invalidos_e_propria_serie() -> None:
    supino = _obter_exercicio_por_termo("Supino Reto")

    assert verificar_recorde_serie(supino.id, 0.0, 10)["eh_pr_carga"] is False
    assert verificar_recorde_serie(supino.id, -20.0, 10)["eh_pr_1rm"] is False
    assert verificar_recorde_serie(supino.id, 80.0, 0)["eh_pr_carga"] is False

    s1 = iniciar_sessao(None)
    # Series de aquecimento nao devem entrar no historico de recorde
    registrar_serie(s1.id, supino.id, 1, 120.0, 10, 4, "A")
    registrar_serie(s1.id, supino.id, 2, 130.0, 10, 4, "W_UP")

    # Primeira serie valida continua nao gerando falso PR
    sr_valida = registrar_serie(s1.id, supino.id, 3, 70.0, 8, 2, "W")
    res_valida = verificar_recorde_serie(supino.id, 70.0, 8, serie_atual_id=sr_valida.id)
    assert res_valida["eh_pr_carga"] is False
    assert res_valida["eh_pr_1rm"] is False

    # Serie nova de 75kg supera apenas 70kg (ignora aquecimentos de 120/130kg)
    sr_nova = registrar_serie(s1.id, supino.id, 4, 75.0, 8, 1, "W")
    res_nova = verificar_recorde_serie(supino.id, 75.0, 8, serie_atual_id=sr_nova.id)
    assert res_nova["eh_pr_carga"] is True
    assert res_nova["carga_anterior_max"] == 70.0


# --- Volume Semanal por Grupo Muscular ---


def test_obter_volume_semanal_faixas_ordenacao_e_janela_7_dias() -> None:
    supino = _obter_exercicio_por_termo("Supino Reto")
    puxada = _obter_exercicio_por_termo("Puxada Alta")
    agacho = _obter_exercicio_por_termo("Agachamento")

    # Sessao recente (dentro de 7 dias)
    s_recente = iniciar_sessao(None)
    # Peito: 3 series validas (2 W + 1 F) + 1 aquecimento (ignorada) -> Baixo
    registrar_serie(s_recente.id, supino.id, 1, 80.0, 10, 2, "W")
    registrar_serie(s_recente.id, supino.id, 2, 80.0, 10, 1, "W")
    registrar_serie(s_recente.id, supino.id, 3, 75.0, 8, 0, "F")
    registrar_serie(s_recente.id, supino.id, 4, 40.0, 12, 4, "A")

    # Costas: 12 series validas -> Ideal
    for i in range(1, 13):
        registrar_serie(s_recente.id, puxada.id, i, 60.0, 10, 2, "W")

    # Pernas: 22 series validas -> Alto
    for i in range(1, 23):
        registrar_serie(s_recente.id, agacho.id, i, 100.0, 8, 2, "W")
    finalizar_sessao(s_recente.id)

    # Sessao antiga (15 dias atras -> deve ser excluida)
    s_antiga = iniciar_sessao(None)
    for i in range(1, 6):
        registrar_serie(s_antiga.id, supino.id, i, 100.0, 10, 1, "W")
    finalizar_sessao(s_antiga.id)
    with get_db_session() as db:
        obj = db.get(SessaoTreino, s_antiga.id)
        data_antiga = datetime.now() - timedelta(days=15)
        obj.data_inicio = data_antiga
        obj.data_fim = data_antiga + timedelta(minutes=50)

    volume = obter_volume_semanal_por_musculo(dias=7)
    assert [v["grupo_muscular"] for v in volume] == ["Pernas", "Costas", "Peito"]

    assert volume[0] == {
        "grupo_muscular": "Pernas",
        "series_validas": 22,
        "volume_kg": 17600.0,
        "faixa_status": "Alto",
    }
    assert volume[1] == {
        "grupo_muscular": "Costas",
        "series_validas": 12,
        "volume_kg": 7200.0,
        "faixa_status": "Ideal",
    }
    assert volume[2] == {
        "grupo_muscular": "Peito",
        "series_validas": 3,
        "volume_kg": 2200.0,
        "faixa_status": "Baixo",
    }


# --- Backup e Restauracao (backup_service.py) ---


def test_backup_export_mutacao_e_restore_preserva_ids() -> None:
    ex = _obter_exercicio_por_termo("Supino Reto")
    ficha = criar_ficha(
        nome="Ficha Teste Backup",
        descricao="Fixture explicita de backup",
        itens=[
            {
                "exercicio_id": ex.id,
                "ordem": 1,
                "series_alvo": 4,
                "reps_alvo": "8-10",
                "descanso_segundos": 90,
            }
        ],
    )
    atualizar_nota_exercicio(ex.id, "Banco no furo 2")

    s1 = iniciar_sessao(ficha.id, peso_corporal_kg=78.0)
    sr1 = registrar_serie(s1.id, ex.id, 1, 85.0, 8, 1, "W")
    finalizar_sessao(s1.id, notas="Sessao backup", fc_media=145, percepcao_esforco=8, calorias_manuais=400)

    c1 = registrar_sessao_cardio("Corrida Rua", 1500, 5.0, fc_media=158, percepcao_esforco=8)
    adicionar_agua(date.today(), 1250)
    set_config("theme_mode", "light")

    backup_json = exportar_backup_json()
    payload = json.loads(backup_json)
    assert payload["schema_version"] == "1.5"
    assert "exported_at" in payload
    assert set(payload["tables"].keys()) == {t.name for t in TABELAS_BACKUP}

    # Mutacoes apos exportacao
    ex_extra = criar_exercicio("Exercicio Extra Temporario", "Core", "Peso Corporal")
    set_config("theme_mode", "dark")
    adicionar_agua(date.today(), 1000)

    resumo = importar_backup_json(backup_json)
    assert resumo["sessoes_treino"] == 1
    assert resumo["series_executadas"] == 1
    assert resumo["sessoes_cardio"] == 1

    # Garantir restauracao fiel e IDs preservados
    ex_ids = {e.id for e in listar_exercicios()}
    assert ex.id in ex_ids
    assert ex_extra.id not in ex_ids
    assert _obter_exercicio_por_termo(ex.nome).nota_fixa == "Banco no furo 2"
    assert get_config("theme_mode") == "light"
    assert obter_ou_criar_dia(date.today())["registro"].agua_consumida_ml == 1250
    cardios = listar_sessoes_cardio()
    assert len(cardios) == 1 and cardios[0].id == c1.id
    with get_db_session() as db:
        s_rest = db.get(SessaoTreino, s1.id)
        assert s_rest is not None and s_rest.series[0].id == sr1.id


def test_backup_rollback_atomico_em_erros() -> None:
    ex_guardado = criar_exercicio("Exercicio Protegido Rollback", "Core", "Peso Corporal")
    set_config("theme_mode", "dark")
    backup_valido = json.loads(exportar_backup_json())

    # 1. JSON malformado
    with pytest.raises(ValueError):
        importar_backup_json("{json-invalido")

    # 2. Chaves obrigatorias ausentes
    with pytest.raises(ValueError):
        importar_backup_json(json.dumps({"schema_version": "1.5"}))

    with pytest.raises(ValueError):
        importar_backup_json(
            json.dumps({"schema_version": "1.5", "exported_at": "2026-12-18T12:00:00", "tables": {}})
        )

    # 3. Violacao de chave estrangeira -> deve fazer rollback completo
    backup_fk_invalida = dict(backup_valido)
    backup_fk_invalida.pop("checksum_sha256", None)
    backup_fk_invalida["tables"] = {k: list(v) for k, v in backup_valido["tables"].items()}
    backup_fk_invalida["tables"]["series_executadas"].append(
        {
            "id": 99999,
            "sessao_id": 888888,
            "exercicio_id": ex_guardado.id,
            "numero_serie": 1,
            "carga_kg": 50.0,
            "repeticoes": 10,
            "rir": 2,
            "tipo_serie": "W",
        }
    )
    with pytest.raises(IntegrityError):
        importar_backup_json(json.dumps(backup_fk_invalida))

    # Banco atual permanece intacto
    assert any(e.id == ex_guardado.id for e in listar_exercicios())
    assert get_config("theme_mode") == "dark"
