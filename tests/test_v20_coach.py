from datetime import date, timedelta

from models.nutrition_models import SuplementoEstoque
from core.database import get_db_session
from services.coach_service import (
    obter_panorama_estoque_suplementos,
    responder_coach_local,
    sugerir_progressao_exercicio,
)
from services.workout_service import (
    criar_ficha,
    finalizar_sessao,
    iniciar_sessao,
    listar_exercicios,
    registrar_serie,
)


def _obter_exercicio_por_termo(termo: str):
    return next(ex for ex in listar_exercicios() if termo in ex.nome)


def _criar_suplemento(
    nome: str,
    peso_total_g: float,
    peso_restante_g: float,
    dose_padrao_g: float,
    consumo_diario_padrao: float,
    quantidade_total: float = 0.0,
    quantidade_atual: float = 0.0,
) -> int:
    with get_db_session() as session:
        sup = SuplementoEstoque(
            nome=nome,
            unidade="doses",
            peso_total_g=peso_total_g,
            peso_restante_g=peso_restante_g,
            dose_padrao_g=dose_padrao_g,
            quantidade_total=quantidade_total,
            quantidade_atual=quantidade_atual,
            consumo_diario_padrao=consumo_diario_padrao,
            alerta_minimo_percentual=20.0,
            ativo=True,
        )
        session.add(sup)
        session.flush()
        return sup.id


# --- Panorama de Estoque de Suplementos ---


def test_panorama_estoque_classificacao_e_ordenacao() -> None:
    _criar_suplemento(
        nome="Whey Estavel",
        peso_total_g=900.0,
        peso_restante_g=750.0,
        dose_padrao_g=30.0,
        consumo_diario_padrao=1.0,
    )
    _criar_suplemento(
        nome="Creatina Critica",
        peso_total_g=300.0,
        peso_restante_g=25.0,
        dose_padrao_g=5.0,
        consumo_diario_padrao=1.0,
    )
    _criar_suplemento(
        nome="Beta Atencao",
        peso_total_g=200.0,
        peso_restante_g=50.0,
        dose_padrao_g=5.0,
        consumo_diario_padrao=1.0,
    )

    panorama = obter_panorama_estoque_suplementos()
    assert [item["nome"] for item in panorama] == [
        "Creatina Critica",
        "Beta Atencao",
        "Whey Estavel",
    ]

    critico, atencao, estavel = panorama
    assert critico["status_estoque"] == "Critico"
    assert critico["doses_restantes"] == 5
    assert critico["dias_autonomia"] == 5
    assert critico["percentual_restante"] == round((25.0 / 300.0) * 100.0, 1)
    assert critico["data_prevista_termino"] == (
        date.today() + timedelta(days=5)
    ).strftime("%d/%m/%Y")

    assert atencao["status_estoque"] == "Atencao"
    assert atencao["doses_restantes"] == 10
    assert atencao["dias_autonomia"] == 10
    assert atencao["percentual_restante"] == 25.0

    assert estavel["status_estoque"] == "Estavel"
    assert estavel["doses_restantes"] == 25
    assert estavel["dias_autonomia"] == 25
    assert estavel["percentual_restante"] == round((750.0 / 900.0) * 100.0, 1)


def test_panorama_estoque_protecao_divisao_por_zero() -> None:
    _criar_suplemento(
        nome="Zerado Total",
        peso_total_g=0.0,
        peso_restante_g=0.0,
        dose_padrao_g=0.0,
        consumo_diario_padrao=0.0,
    )
    _criar_suplemento(
        nome="Sem Estoque",
        peso_total_g=300.0,
        peso_restante_g=0.0,
        dose_padrao_g=5.0,
        consumo_diario_padrao=1.0,
    )

    panorama = obter_panorama_estoque_suplementos()
    assert len(panorama) == 2
    for item in panorama:
        assert item["percentual_restante"] == 0.0
        assert item["doses_restantes"] == 0
        assert item["dias_autonomia"] == 0
        assert item["data_prevista_termino"] is None
        assert item["status_estoque"] == "Critico"


# --- Motor de Progressao Automatica ---


def test_sugerir_progressao_sem_historico_e_ignora_aquecimento() -> None:
    ex = _obter_exercicio_por_termo("Supino Reto")
    res_vazio = sugerir_progressao_exercicio(ex.id)
    assert res_vazio["status"] == "Sem Historico"

    s1 = iniciar_sessao(ficha_id=None)
    registrar_serie(s1.id, ex.id, 1, 40.0, 12, 5, "A")
    finalizar_sessao(s1.id)

    res_so_aquec = sugerir_progressao_exercicio(ex.id)
    assert res_so_aquec["status"] == "Sem Historico"


def test_sugerir_progressao_subir_carga_leve_e_pesada() -> None:
    ex_leve = _obter_exercicio_por_termo("Rosca Direta")
    ex_pesado = _obter_exercicio_por_termo("Agachamento Livre")

    s1 = iniciar_sessao(ficha_id=None)
    registrar_serie(s1.id, ex_leve.id, 1, 20.0, 12, 3, "W")
    registrar_serie(s1.id, ex_leve.id, 2, 20.0, 12, 2, "W")
    registrar_serie(s1.id, ex_pesado.id, 1, 100.0, 8, 2, "W")
    registrar_serie(s1.id, ex_pesado.id, 2, 100.0, 8, 2, "W")
    finalizar_sessao(s1.id)

    prog_leve = sugerir_progressao_exercicio(ex_leve.id)
    assert prog_leve["status"] == "Subir Carga"
    assert prog_leve["carga_ultima"] == 20.0
    assert prog_leve["carga_sugerida"] == 22.0

    prog_pesado = sugerir_progressao_exercicio(ex_pesado.id)
    assert prog_pesado["status"] == "Subir Carga"
    assert prog_pesado["carga_ultima"] == 100.0
    assert prog_pesado["carga_sugerida"] == 105.0


def test_sugerir_progressao_manter_por_rir_baixo_ou_queda_reps() -> None:
    ex_rir = _obter_exercicio_por_termo("Puxada Alta")
    ex_queda = _obter_exercicio_por_termo("Leg Press")

    s1 = iniciar_sessao(ficha_id=None)
    registrar_serie(s1.id, ex_rir.id, 1, 60.0, 10, 1, "W")
    registrar_serie(s1.id, ex_rir.id, 2, 60.0, 10, 0, "F")
    registrar_serie(s1.id, ex_queda.id, 1, 120.0, 12, 3, "W")
    registrar_serie(s1.id, ex_queda.id, 2, 120.0, 9, 2, "W")
    finalizar_sessao(s1.id)

    prog_rir = sugerir_progressao_exercicio(ex_rir.id)
    assert prog_rir["status"] == "Manter Carga"
    assert prog_rir["carga_sugerida"] == 60.0

    prog_queda = sugerir_progressao_exercicio(ex_queda.id)
    assert prog_queda["status"] == "Manter Carga"
    assert prog_queda["carga_sugerida"] == 120.0


# --- Roteador Local do P4 Coach ---


def test_coach_estoque_geral_e_typo() -> None:
    _criar_suplemento(
        nome="Creatina Growth 250g",
        peso_total_g=250.0,
        peso_restante_g=100.0,
        dose_padrao_g=5.0,
        consumo_diario_padrao=1.0,
    )

    resp_geral = responder_coach_local("Estoque de suplementos")
    assert resp_geral["intencao"] == "estoque_suplementos"
    assert "Creatina Growth 250g" in resp_geral["resposta"]

    resp_typo = responder_coach_local("creatinna")
    assert resp_typo["intencao"] == "estoque_suplementos"
    assert "Creatina Growth 250g" in resp_typo["resposta"]


def test_coach_recorde_com_typo_e_volume_semanal() -> None:
    ex = _obter_exercicio_por_termo("Supino Reto")
    ficha = criar_ficha(
        nome="Treino Peito",
        descricao="Teste coach",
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
    s1 = iniciar_sessao(ficha.id)
    registrar_serie(s1.id, ex.id, 1, 80.0, 10, 2, "W")
    finalizar_sessao(s1.id)

    resp_pr = responder_coach_local("recorde supin reto")
    assert resp_pr["intencao"] == "progressao_exercicio"
    assert "Supino Reto" in resp_pr["titulo"] or "Supino Reto" in resp_pr["resposta"]

    resp_vol = responder_coach_local("Volume semanal")
    assert resp_vol["intencao"] == "volume_semanal"
    assert "Peito" in resp_vol["resposta"]


def test_coach_resumo_ultimo_treino_vazio_e_com_dados() -> None:
    resp_vazio = responder_coach_local("Ultimo treino")
    assert resp_vazio["intencao"] == "resumo_treino"
    assert resp_vazio["resposta"]

    ex = _obter_exercicio_por_termo("Agachamento Livre")
    s1 = iniciar_sessao(ficha_id=None)
    registrar_serie(s1.id, ex.id, 1, 90.0, 8, 2, "W")
    finalizar_sessao(s1.id, calorias_manuais=380)

    resp_cheio = responder_coach_local("Ultimo treino")
    assert resp_cheio["intencao"] == "resumo_treino"
    assert "720" in resp_cheio["resposta"] or "380" in resp_cheio["resposta"]


def test_coach_calculadoras_1rm_e_anilhas() -> None:
    resp_1rm = responder_coach_local("1RM 80 10")
    assert resp_1rm["intencao"] == "calculadora_1rm"
    assert "106.7" in resp_1rm["resposta"]

    resp_anilhas = responder_coach_local("anilhas 70")
    assert resp_anilhas["intencao"] == "calculadora_anilhas"
    assert "20" in resp_anilhas["resposta"]
    assert "5" in resp_anilhas["resposta"]

    resp_leve = responder_coach_local("anilhas 15")
    assert resp_leve["intencao"] == "calculadora_anilhas"
    assert "20" in resp_leve["resposta"]


def test_coach_ofensiva_e_fallback() -> None:
    resp_ofensiva = responder_coach_local("qual minha ofensiva e meu titulo")
    assert resp_ofensiva["intencao"] == "ofensiva"
    assert "Ofensiva atual:" in resp_ofensiva["resposta"]

    resp_fallback = responder_coach_local("assunto completamente aleatorio xyz")
    assert resp_fallback["resposta"]
    assert isinstance(resp_fallback["sugestoes"], list)
    assert len(resp_fallback["sugestoes"]) > 0
