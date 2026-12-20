from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from core.database import get_db_session
from models.cardio_models import SessaoCardio
from models.config_models import get_config, set_config
from models.workout_models import SessaoTreino

CHAVE_META_SEMANAL_OFENSIVA = "streak_meta_semanal"
META_SEMANAL_PADRAO = 5

TITULOS_HONRA: tuple[tuple[int, str], ...] = (
    (0, "Sem Ofensiva"),
    (1, "Aquecimento"),
    (7, "Consistente"),
    (15, "Disciplinado"),
    (30, "Veterano do Ferro"),
    (60, "Implacável"),
    (100, "Centurião"),
    (180, "Lenda P4"),
)


def obter_meta_semanal_ofensiva() -> int:
    """Le a meta semanal de dias de treino do app_config (padrao 5, faixa 1..7)."""
    valor_raw = get_config(CHAVE_META_SEMANAL_OFENSIVA, str(META_SEMANAL_PADRAO))
    try:
        meta = int(str(valor_raw).strip())
    except (TypeError, ValueError):
        return META_SEMANAL_PADRAO
    if 1 <= meta <= 7:
        return meta
    return META_SEMANAL_PADRAO


def definir_meta_semanal_ofensiva(dias: int) -> int:
    """Valida (1..7) e persiste a meta semanal da ofensiva no app_config."""
    if isinstance(dias, bool) or not isinstance(dias, int) or not (1 <= dias <= 7):
        raise ValueError("A meta semanal da ofensiva deve ser um inteiro entre 1 e 7.")
    set_config(CHAVE_META_SEMANAL_OFENSIVA, str(dias))
    return dias


def obter_titulo_honra(dias_ofensiva: int) -> dict[str, Any]:
    """Resolve titulo atual, proximo titulo, dias restantes e progresso na faixa."""
    dias = max(0, int(dias_ofensiva))
    indice_atual = 0
    for idx, (minimo, _) in enumerate(TITULOS_HONRA):
        if dias >= minimo:
            indice_atual = idx
        else:
            break

    minimo_atual, titulo_atual = TITULOS_HONRA[indice_atual]
    if indice_atual >= len(TITULOS_HONRA) - 1:
        return {
            "titulo_atual": titulo_atual,
            "proximo_titulo": None,
            "dias_para_proximo": 0,
            "progresso_nivel": 1.0,
        }

    minimo_proximo, proximo_titulo = TITULOS_HONRA[indice_atual + 1]
    faixa = max(1, minimo_proximo - minimo_atual)
    progresso = min(1.0, max(0.0, (dias - minimo_atual) / faixa))

    return {
        "titulo_atual": titulo_atual,
        "proximo_titulo": proximo_titulo,
        "dias_para_proximo": max(0, minimo_proximo - dias),
        "progresso_nivel": round(progresso, 4),
    }


def _inicio_semana_iso(data_alvo: date) -> date:
    """Retorna a segunda-feira da semana ISO correspondente a data_alvo."""
    return data_alvo - timedelta(days=data_alvo.weekday())


def _coletar_datas_treino_unicas(ate_data: date) -> set[date]:
    """Coleta todas as datas unicas com musculacao concluida ou cardio ate ate_data."""
    datas: set[date] = set()
    with get_db_session() as session:
        datas_musculacao = session.scalars(
            select(SessaoTreino.data_inicio).where(
                SessaoTreino.data_fim.is_not(None)
            )
        ).all()
        for dt_m in datas_musculacao:
            if dt_m is not None:
                d_m = dt_m.date()
                if d_m <= ate_data:
                    datas.add(d_m)

        datas_cardio = session.scalars(select(SessaoCardio.data)).all()
        for dt_c in datas_cardio:
            if dt_c is not None:
                d_c = dt_c.date()
                if d_c <= ate_data:
                    datas.add(d_c)

    return datas


def calcular_ofensiva(hoje: date | None = None) -> dict[str, Any]:
    """Calcula a ofensiva com meta semanal flexivel, recorde historico e titulo de honra."""
    data_ref = hoje or date.today()
    meta_semanal = obter_meta_semanal_ofensiva()
    segunda_atual = _inicio_semana_iso(data_ref)

    datas_unicas = _coletar_datas_treino_unicas(data_ref)
    semanas: dict[date, set[date]] = {}
    for d in datas_unicas:
        seg = _inicio_semana_iso(d)
        semanas.setdefault(seg, set()).add(d)

    dias_semana_atual = semanas.get(segunda_atual, set())
    treinos_semana_atual = len(dias_semana_atual)
    ofensiva_dias = treinos_semana_atual
    semanas_consecutivas = 1 if treinos_semana_atual >= meta_semanal else 0

    semana_cursor = segunda_atual - timedelta(days=7)
    while len(semanas.get(semana_cursor, set())) >= meta_semanal:
        ofensiva_dias += len(semanas[semana_cursor])
        semanas_consecutivas += 1
        semana_cursor -= timedelta(days=7)

    # Calculo cronologico da maior ofensiva historica
    maior_ofensiva_dias = ofensiva_dias
    if semanas:
        semanas_ordenadas = sorted(semanas.keys())
        cadeia_fechada = 0
        ultima_semana_qualificada: date | None = None

        for seg in semanas_ordenadas:
            qtd_dias = len(semanas[seg])
            if (
                ultima_semana_qualificada is not None
                and seg == ultima_semana_qualificada + timedelta(days=7)
            ):
                ofensiva_na_semana = cadeia_fechada + qtd_dias
            else:
                cadeia_fechada = 0
                ofensiva_na_semana = qtd_dias

            if ofensiva_na_semana > maior_ofensiva_dias:
                maior_ofensiva_dias = ofensiva_na_semana

            if qtd_dias >= meta_semanal:
                cadeia_fechada = ofensiva_na_semana
                ultima_semana_qualificada = seg
            else:
                cadeia_fechada = 0
                ultima_semana_qualificada = None

    faltam_semana_atual = max(0, meta_semanal - treinos_semana_atual)
    meta_semana_cumprida = treinos_semana_atual >= meta_semanal
    dias_semana_flags = [
        (segunda_atual + timedelta(days=i)) in dias_semana_atual
        for i in range(7)
    ]
    treinou_hoje = data_ref in dias_semana_atual

    info_titulo = obter_titulo_honra(ofensiva_dias)

    return {
        "ofensiva_dias": ofensiva_dias,
        "semanas_consecutivas": semanas_consecutivas,
        "maior_ofensiva_dias": maior_ofensiva_dias,
        "treinos_semana_atual": treinos_semana_atual,
        "meta_semanal": meta_semanal,
        "faltam_semana_atual": faltam_semana_atual,
        "meta_semana_cumprida": meta_semana_cumprida,
        "dias_semana_flags": dias_semana_flags,
        "treinou_hoje": treinou_hoje,
        **info_titulo,
    }
