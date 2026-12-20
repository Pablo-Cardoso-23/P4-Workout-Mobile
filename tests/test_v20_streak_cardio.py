from datetime import date, datetime

import pytest
from sqlalchemy import func, select

from core.database import get_db_session
from models.cardio_models import SessaoCardio
from models.config_models import get_config
from models.nutrition_models import (
    ItemChecklistNutri,
    LojaSuplemento,
    MetaNutricional,
    RegistroBiometria,
    SuplementoEstoque,
)
from models.workout_models import (
    Exercicio,
    Ficha,
    FichaExercicio,
    SerieExecutada,
    SessaoTreino,
)
from services.cardio_service import (
    MODALIDADES_CARDIO,
    TABELA_METS,
    calcular_metricas_cardio,
)
from services.streak_service import (
    calcular_ofensiva,
    definir_meta_semanal_ofensiva,
    obter_meta_semanal_ofensiva,
    obter_titulo_honra,
)


def _add_musc(dia: date) -> None:
    dt = datetime(dia.year, dia.month, dia.day, 18, 0)
    with get_db_session() as session:
        session.add(
            SessaoTreino(data_inicio=dt, data_fim=dt, duracao_segundos=3600)
        )


def _add_cardio(dia: date) -> None:
    dt = datetime(dia.year, dia.month, dia.day, 7, 30)
    with get_db_session() as session:
        session.add(
            SessaoCardio(
                data=dt,
                modalidade="Corrida Rua",
                duracao_segundos=1800,
                distancia_km=5.0,
            )
        )


# --- Ofensiva (streak_service.py) ---


def test_meta_semanal_ofensiva_validacao() -> None:
    assert obter_meta_semanal_ofensiva() == 5
    for val in (1, 4, 7):
        assert definir_meta_semanal_ofensiva(val) == val
        assert obter_meta_semanal_ofensiva() == val

    for invalido in (0, 8, -2):
        with pytest.raises(ValueError):
            definir_meta_semanal_ofensiva(invalido)


def test_ofensiva_deduplicacao_mesmo_dia() -> None:
    hoje = date(2026, 2, 3)
    _add_musc(hoje)
    _add_cardio(hoje)

    res = calcular_ofensiva(hoje=hoje)
    assert res["ofensiva_dias"] == 1
    assert res["treinos_semana_atual"] == 1
    assert res["treinou_hoje"] is True


def test_ofensiva_protege_fim_de_semana_e_reposicao_feriado() -> None:
    # Semana 1 (2026-01-05 Seg a 2026-01-11 Dom): Seg..Sex = 5 dias (folga Sab/Dom)
    for d in (
        date(2026, 1, 5),
        date(2026, 1, 6),
        date(2026, 1, 7),
        date(2026, 1, 8),
        date(2026, 1, 9),
    ):
        _add_musc(d)

    res_sab = calcular_ofensiva(hoje=date(2026, 1, 10))
    res_dom = calcular_ofensiva(hoje=date(2026, 1, 11))
    assert res_sab["ofensiva_dias"] == 5
    assert res_sab["meta_semana_cumprida"] is True
    assert res_dom["ofensiva_dias"] == 5

    # Semana 2 (2026-01-12 Seg a 2026-01-18 Dom): falta quarta (14) e repoem sabado (17)
    for d in (
        date(2026, 1, 12),
        date(2026, 1, 13),
        date(2026, 1, 15),
        date(2026, 1, 16),
        date(2026, 1, 17),
    ):
        _add_musc(d)

    # Segunda seguinte (2026-01-19) mantem os 10 dias acumulados
    _add_musc(date(2026, 1, 19))
    res_pos_reposicao = calcular_ofensiva(hoje=date(2026, 1, 19))
    assert res_pos_reposicao["ofensiva_dias"] == 11
    assert res_pos_reposicao["semanas_consecutivas"] == 2


def test_ofensiva_quebra_real_preserva_recorde_historico() -> None:
    # Semana 1: 5 dias (qualifica)
    for d in (
        date(2026, 1, 5),
        date(2026, 1, 6),
        date(2026, 1, 7),
        date(2026, 1, 8),
        date(2026, 1, 9),
    ):
        _add_musc(d)
    # Semana 2: 3 dias (quebra meta 5)
    for d in (date(2026, 1, 12), date(2026, 1, 14), date(2026, 1, 16)):
        _add_musc(d)
    # Semana 3 (atual): 2 dias
    for d in (date(2026, 1, 19), date(2026, 1, 20)):
        _add_musc(d)

    res = calcular_ofensiva(hoje=date(2026, 1, 21))
    assert res["ofensiva_dias"] == 2
    assert res["semanas_consecutivas"] == 0
    assert res["maior_ofensiva_dias"] == 8


def test_ofensiva_virada_de_ano() -> None:
    # Semana ISO de virada: 2025-12-29 (Seg) a 2026-01-04 (Dom)
    for d in (
        date(2025, 12, 29),
        date(2025, 12, 30),
        date(2025, 12, 31),
        date(2026, 1, 2),
        date(2026, 1, 3),
    ):
        _add_musc(d)
    _add_cardio(date(2026, 1, 5))

    res = calcular_ofensiva(hoje=date(2026, 1, 5))
    assert res["ofensiva_dias"] == 6
    assert res["semanas_consecutivas"] == 1


def test_progressao_titulos_honra() -> None:
    casos = (
        (0, "Sem Ofensiva"),
        (1, "Aquecimento"),
        (7, "Consistente"),
        (15, "Disciplinado"),
        (30, "Veterano do Ferro"),
        (60, "Implacável"),
        (100, "Centurião"),
        (180, "Lenda P4"),
        (240, "Lenda P4"),
    )
    for dias, esperado in casos:
        info = obter_titulo_honra(dias)
        assert info["titulo_atual"] == esperado
        if dias >= 180:
            assert info["proximo_titulo"] is None
            assert info["dias_para_proximo"] == 0
            assert info["progresso_nivel"] == 1.0
        else:
            assert info["proximo_titulo"] is not None
            assert info["dias_para_proximo"] > 0


# --- Cardio (cardio_service.py) ---


def test_catalogo_cardio_21_modalidades_e_calorias() -> None:
    assert len(MODALIDADES_CARDIO) == 21
    assert len(set(MODALIDADES_CARDIO)) == 21
    assert "Bicicleta Indoor (Moderada)" in MODALIDADES_CARDIO
    assert "Spinning / Bicicleta Indoor (Intensa)" in MODALIDADES_CARDIO

    for mod in MODALIDADES_CARDIO:
        assert mod in TABELA_METS
        assert TABELA_METS[mod] > 0
        metricas = calcular_metricas_cardio(mod, 1800, 5.0, peso_usuario_kg=75.0)
        assert metricas["calorias_estimadas"] > 0
        assert metricas["pace_medio_str"] == "6:00 /km"


# --- Seed Limpo (core/seed.py) ---


def test_init_db_seed_limpo() -> None:
    assert get_config("theme_mode") == "system"
    assert get_config("streak_meta_semanal") == "5"

    with get_db_session() as session:
        exercicios = list(session.scalars(select(Exercicio)).all())
        assert len(exercicios) == 20
        assert all(ex.nota_fixa is None for ex in exercicios)

        for modelo in (
            Ficha,
            FichaExercicio,
            SessaoTreino,
            SerieExecutada,
            SessaoCardio,
            ItemChecklistNutri,
            LojaSuplemento,
            MetaNutricional,
            RegistroBiometria,
            SuplementoEstoque,
        ):
            total = session.scalar(select(func.count(modelo.id))) or 0
            assert total == 0, f"Esperava 0 registros em {modelo.__tablename__}"
