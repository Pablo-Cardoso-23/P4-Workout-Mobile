from datetime import date, datetime, timedelta
import difflib
import re
from typing import Any
import unicodedata

from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from core.database import get_db_session
from models.cardio_models import SessaoCardio
from models.nutrition_models import SuplementoEstoque
from models.workout_models import (
    Exercicio,
    Ficha,
    FichaExercicio,
    SerieExecutada,
    SessaoTreino,
)
from services.analytics_service import (
    calcular_epley_1rm,
    obter_historico_biometria,
    obter_volume_semanal_por_musculo,
)
from services.streak_service import calcular_ofensiva

SUGESTOES_PADRAO: list[str] = [
    "Estoque de suplementos",
    "Volume semanal",
    "Resumo da semana",
    "Recorde Supino Reto",
    "1rm 80 10",
    "Anilhas 80kg",
]

STOPWORDS_BUSCA = frozenset(
    {
        "a",
        "acabar",
        "acabando",
        "as",
        "autonomia",
        "carga",
        "colocar",
        "como",
        "comprar",
        "da",
        "das",
        "de",
        "do",
        "dos",
        "doses",
        "e",
        "em",
        "esta",
        "estoque",
        "evolucao",
        "fazer",
        "geral",
        "historico",
        "meu",
        "minha",
        "na",
        "nas",
        "no",
        "nos",
        "o",
        "os",
        "panorama",
        "para",
        "pegar",
        "peso",
        "pote",
        "potes",
        "pr",
        "progressao",
        "proxima",
        "qual",
        "quanto",
        "recorde",
        "repor",
        "reposicao",
        "subir",
        "sugestao",
        "suplemento",
        "suplementos",
        "todos",
        "ultimo",
    }
)

ANILHAS_COMERCIAIS: tuple[float, ...] = (20.0, 15.0, 10.0, 5.0, 2.5, 1.25)


def _normalizar_texto(texto: str) -> str:
    """Converte para minusculas, remove acentos via unicodedata e limpa pontuacao."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem_acentos = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    limpo = re.sub(r"[^a-z0-9.,/\s-]", " ", sem_acentos.lower())
    return re.sub(r"\s+", " ", limpo).strip()


def _extrair_faixa_reps(reps_alvo: str | None) -> tuple[int, int | None]:
    """Extrai (min_reps, topo_reps) de strings como '8-12' ou '10'."""
    if not reps_alvo:
        return 6, None
    numeros = [int(n) for n in re.findall(r"\d+", reps_alvo)]
    if not numeros:
        return 6, None
    if len(numeros) == 1:
        return numeros[0], numeros[0]
    return min(numeros), max(numeros)


def obter_panorama_estoque_suplementos() -> list[dict[str, Any]]:
    """Calcula percentual, doses restantes, autonomia, data prevista de termino e status do estoque."""
    hoje = date.today()
    with get_db_session() as session:
        stmt = (
            select(SuplementoEstoque)
            .where(SuplementoEstoque.ativo.is_(True))
            .order_by(SuplementoEstoque.id.asc())
        )
        suplementos = list(session.scalars(stmt).all())

        panorama: list[dict[str, Any]] = []
        for sup in suplementos:
            dose_g = float(getattr(sup, "dose_padrao_g", 0.0) or 0.0)
            peso_tot = float(getattr(sup, "peso_total_g", 0.0) or 0.0)
            peso_rest = max(0.0, float(getattr(sup, "peso_restante_g", 0.0) or 0.0))
            qtd_tot = float(getattr(sup, "quantidade_total", 0.0) or 0.0)
            qtd_atual = max(0.0, float(getattr(sup, "quantidade_atual", 0.0) or 0.0))
            consumo_diario = max(0.0, float(getattr(sup, "consumo_diario_padrao", 0.0) or 0.0))

            if peso_tot > 0.0:
                percentual_restante = round(
                    min(100.0, max(0.0, (peso_rest / peso_tot) * 100.0)),
                    1,
                )
                if dose_g > 0.0:
                    doses_restantes = max(0, int(round(peso_rest / dose_g)))
                    doses_totais = max(0, int(round(peso_tot / dose_g)))
                else:
                    doses_restantes = 0
                    doses_totais = 0
            elif qtd_tot > 0.0:
                percentual_restante = round(
                    min(100.0, max(0.0, (qtd_atual / qtd_tot) * 100.0)),
                    1,
                )
                doses_restantes = max(0, int(round(qtd_atual)))
                doses_totais = max(0, int(round(qtd_tot)))
            else:
                percentual_restante = 0.0
                doses_restantes = 0
                doses_totais = 0

            if doses_restantes <= 0 or consumo_diario <= 0.0:
                dias_autonomia = 0
                data_prevista_termino: str | None = None
            else:
                dias_autonomia = max(0, int(doses_restantes // consumo_diario))
                data_prevista_termino = (
                    hoje + timedelta(days=dias_autonomia)
                ).strftime("%d/%m/%Y")

            if dias_autonomia <= 7 or percentual_restante <= 15.0:
                status_estoque = "Critico"
            elif dias_autonomia <= 15 or percentual_restante <= 30.0:
                status_estoque = "Atencao"
            else:
                status_estoque = "Estavel"

            loja_obj = sup.loja
            panorama.append(
                {
                    "id": sup.id,
                    "nome": sup.nome,
                    "unidade": sup.unidade,
                    "peso_restante_g": round(peso_rest, 1),
                    "peso_total_g": round(peso_tot, 1),
                    "dose_padrao_g": round(dose_g, 1),
                    "doses_restantes": doses_restantes,
                    "doses_totais": doses_totais,
                    "consumo_diario_padrao": round(consumo_diario, 1),
                    "percentual_restante": percentual_restante,
                    "dias_autonomia": dias_autonomia,
                    "data_prevista_termino": data_prevista_termino,
                    "status_estoque": status_estoque,
                    "loja_nome": loja_obj.nome if loja_obj is not None else None,
                    "loja_url": loja_obj.url if loja_obj is not None else None,
                }
            )

        panorama.sort(
            key=lambda item: (
                int(item["dias_autonomia"]),
                float(item["percentual_restante"]),
                str(item["nome"]).lower(),
            )
        )
        return panorama


def sugerir_progressao_exercicio(exercicio_id: int) -> dict[str, Any]:
    """Analisa a ultima sessao concluida com series validas (W/F) e sugere progressao ou manutencao."""
    with get_db_session() as session:
        exercicio = session.get(Exercicio, exercicio_id)
        nome_ex = (
            exercicio.nome
            if exercicio is not None
            else f"Exercicio #{exercicio_id}"
        )

        stmt_ultima_sessao = (
            select(SessaoTreino)
            .join(SerieExecutada, SerieExecutada.sessao_id == SessaoTreino.id)
            .where(
                SessaoTreino.data_fim.is_not(None),
                SerieExecutada.exercicio_id == exercicio_id,
                SerieExecutada.tipo_serie.in_(["W", "F"]),
                SerieExecutada.carga_kg > 0.0,
                SerieExecutada.repeticoes > 0,
            )
            .order_by(desc(SessaoTreino.data_fim), desc(SessaoTreino.id))
            .limit(1)
        )
        ultima_sessao = session.scalar(stmt_ultima_sessao)

        if ultima_sessao is None:
            return {
                "exercicio_nome": nome_ex,
                "status": "Sem Historico",
                "carga_ultima": 0.0,
                "carga_sugerida": 0.0,
                "reps_referencia": 0,
                "rir_medio": None,
                "resumo_curto": "Sem historico valido. Registre series de trabalho (W) para receber sugestao.",
            }

        stmt_series = (
            select(SerieExecutada)
            .where(
                SerieExecutada.sessao_id == ultima_sessao.id,
                SerieExecutada.exercicio_id == exercicio_id,
                SerieExecutada.tipo_serie.in_(["W", "F"]),
                SerieExecutada.carga_kg > 0.0,
                SerieExecutada.repeticoes > 0,
            )
            .order_by(SerieExecutada.numero_serie.asc(), SerieExecutada.id.asc())
        )
        series_validas = list(session.scalars(stmt_series).all())

        if not series_validas:
            return {
                "exercicio_nome": nome_ex,
                "status": "Sem Historico",
                "carga_ultima": 0.0,
                "carga_sugerida": 0.0,
                "reps_referencia": 0,
                "rir_medio": None,
                "resumo_curto": "Sem historico valido. Registre series de trabalho (W) para receber sugestao.",
            }

        # Busca faixa de repeticoes alvo na ficha da sessao ou em ficha ativa
        ficha_item: FichaExercicio | None = None
        if ultima_sessao.ficha_id is not None:
            ficha_item = session.scalar(
                select(FichaExercicio).where(
                    FichaExercicio.ficha_id == ultima_sessao.ficha_id,
                    FichaExercicio.exercicio_id == exercicio_id,
                )
            )
        if ficha_item is None:
            ficha_item = session.scalar(
                select(FichaExercicio)
                .join(Ficha, FichaExercicio.ficha_id == Ficha.id)
                .where(
                    Ficha.ativa.is_(True),
                    FichaExercicio.exercicio_id == exercicio_id,
                )
                .order_by(Ficha.id.asc())
                .limit(1)
            )

        min_alvo, topo_alvo = _extrair_faixa_reps(
            ficha_item.reps_alvo if ficha_item is not None else None
        )

        carga_ultima = round(
            max(float(s.carga_kg) for s in series_validas),
            1,
        )
        reps_lista = [int(s.repeticoes) for s in series_validas]
        reps_referencia = int(round(sum(reps_lista) / len(reps_lista)))

        rirs_efetivos = [
            int(s.rir)
            if s.rir is not None
            else (0 if s.tipo_serie.upper() == "F" else 2)
            for s in series_validas
        ]
        rir_medio = round(sum(rirs_efetivos) / len(rirs_efetivos), 1)

        houve_queda_reps = any(
            reps_lista[idx] < reps_lista[idx - 1]
            for idx in range(1, len(reps_lista))
        )
        todas_boas_reps_com_reserva = all(
            r >= min_alvo for r in reps_lista
        ) and all(rir_v >= 2 for rir_v in rirs_efetivos)
        atingiu_topo_faixa = (
            topo_alvo is not None
            and all(r >= topo_alvo for r in reps_lista)
        )

        if not houve_queda_reps and rir_medio > 1.0 and (
            todas_boas_reps_com_reserva or atingiu_topo_faixa
        ):
            status = "Subir Carga"
            if carga_ultima < 40.0:
                carga_sugerida = round(carga_ultima + 2.0, 1)
            else:
                incremento = float(
                    max(2, min(10, int(round(carga_ultima * 0.05))))
                )
                carga_sugerida = float(round(carga_ultima + incremento))
            resumo_curto = (
                f"Meta: {carga_sugerida:g} kg (RIR anterior {rir_medio:g})"
            )
        else:
            status = "Manter Carga"
            carga_sugerida = carga_ultima
            if houve_queda_reps:
                resumo_curto = (
                    f"Manter {carga_ultima:g} kg e estabilizar {max(reps_lista)} reps sem queda entre series"
                )
            else:
                resumo_curto = (
                    f"Manter {carga_ultima:g} kg (RIR anterior {rir_medio:g}) para consolidar tecnica"
                )

        return {
            "exercicio_nome": nome_ex,
            "status": status,
            "carga_ultima": carga_ultima,
            "carga_sugerida": carga_sugerida,
            "reps_referencia": reps_referencia,
            "rir_medio": rir_medio,
            "resumo_curto": resumo_curto,
        }


def _buscar_melhor_correspondencia(
    texto_norm: str,
    catalogo: list[tuple[Any, str]],
) -> Any | None:
    """Localiza um exercicio ou suplemento via correspondencia exata, tokens ou difflib."""
    if not texto_norm or not catalogo:
        return None

    tokens_msg = [
        t for t in texto_norm.split() if len(t) >= 3 and t not in STOPWORDS_BUSCA
    ]
    frase_limpa = " ".join(tokens_msg)

    norm_map: list[tuple[Any, str, list[str]]] = []
    for obj, nome in catalogo:
        n_norm = _normalizar_texto(nome)
        n_tokens = [t for t in n_norm.split() if len(t) >= 3]
        norm_map.append((obj, n_norm, n_tokens))

    # 1. Substring completa do nome normalizado na mensagem
    matches_diretos = [
        (len(n_norm), obj)
        for obj, n_norm, _ in norm_map
        if n_norm and n_norm in texto_norm
    ]
    if matches_diretos:
        matches_diretos.sort(key=lambda x: x[0], reverse=True)
        return matches_diretos[0][1]

    if not tokens_msg:
        return None

    # 2. Sobreposicao de tokens significativos + fuzzy por token via difflib
    melhor_score = 0.0
    melhor_obj: Any | None = None

    for obj, n_norm, n_tokens in norm_map:
        if not n_tokens:
            continue
        score = 0.0
        for tm in tokens_msg:
            if tm in n_tokens:
                score += 2.0
            elif any(nt.startswith(tm) or tm.startswith(nt) for nt in n_tokens if len(tm) >= 4):
                score += 1.5
            else:
                proximos = difflib.get_close_matches(tm, n_tokens, n=1, cutoff=0.74)
                if proximos:
                    score += 1.35

        if frase_limpa:
            sim_frase = difflib.SequenceMatcher(None, frase_limpa, n_norm).ratio()
            if sim_frase >= 0.65:
                score += sim_frase * 2.0

        if score > melhor_score:
            melhor_score = score
            melhor_obj = obj

    if melhor_score >= 1.3:
        return melhor_obj

    # 3. Fallback global difflib sobre os nomes completos
    nomes_norm = [n_norm for _, n_norm, _ in norm_map]
    alvo_busca = frase_limpa or texto_norm
    proximos_global = difflib.get_close_matches(
        alvo_busca, nomes_norm, n=1, cutoff=0.62
    )
    if proximos_global:
        escolhido = proximos_global[0]
        for obj, n_norm, _ in norm_map:
            if n_norm == escolhido:
                return obj

    return None


def _responder_calculadora_1rm(texto_norm: str) -> dict[str, Any] | None:
    sem_tag = re.sub(r"\b1\s*rm\b", " ", texto_norm)
    numeros = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", sem_tag)]
    if len(numeros) < 2:
        return None

    carga = numeros[0]
    reps = int(round(numeros[1]))
    if carga <= 0.0 or reps <= 0:
        return {
            "intencao": "calculadora_1rm",
            "titulo": "Calculadora de 1RM (Epley)",
            "resposta": "Informe carga e repeticoes maiores que zero. Exemplo: 1rm 80 10.",
            "sugestoes": ["1rm 80 10", "1rm 100 6", "Anilhas 80kg"],
        }

    um_rm = calcular_epley_1rm(carga, reps)
    linhas = [
        f"Entrada: {carga:g} kg x {reps} reps",
        f"1RM Estimado (Epley): {um_rm:.1f} kg",
        "",
        "Tabela rapida de zonas de carga:",
        f"- 90% (Forca / 3-4 reps): {round(um_rm * 0.90, 1):.1f} kg",
        f"- 85% (Tensao / 5-6 reps): {round(um_rm * 0.85, 1):.1f} kg",
        f"- 80% (Hipertrofia / 7-8 reps): {round(um_rm * 0.80, 1):.1f} kg",
        f"- 75% (Volume / 10-12 reps): {round(um_rm * 0.75, 1):.1f} kg",
    ]
    return {
        "intencao": "calculadora_1rm",
        "titulo": f"1RM Estimado: {um_rm:.1f} kg",
        "resposta": "\n".join(linhas),
        "sugestoes": [f"Anilhas {int(round(um_rm * 0.85))}kg", "Volume semanal", "Resumo da semana"],
    }


def _responder_calculadora_anilhas(texto_norm: str) -> dict[str, Any]:
    numeros = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texto_norm)]
    if not numeros:
        return {
            "intencao": "calculadora_anilhas",
            "titulo": "Calculadora de Anilhas",
            "resposta": "Informe o peso total desejado na barra olimpica (20 kg). Exemplo: anilhas 80 ou barra 70kg.",
            "sugestoes": ["Anilhas 60kg", "Anilhas 80kg", "Anilhas 100kg"],
        }

    peso_total = numeros[0]
    barra_kg = 20.0
    if peso_total < barra_kg:
        return {
            "intencao": "calculadora_anilhas",
            "titulo": "Calculadora de Anilhas",
            "resposta": (
                f"O peso informado ({peso_total:g} kg) e menor que a barra olimpica padrao de 20 kg. "
                "Utilize halteres ou barra menor para essa carga."
            ),
            "sugestoes": ["Anilhas 40kg", "Anilhas 60kg", "1rm 60 10"],
        }
    if peso_total == barra_kg:
        return {
            "intencao": "calculadora_anilhas",
            "titulo": "Montagem para 20 kg",
            "resposta": "Apenas a barra olimpica vazia (20 kg), sem anilhas nas extremidades.",
            "sugestoes": ["Anilhas 60kg", "Anilhas 80kg"],
        }

    peso_por_lado = round((peso_total - barra_kg) / 2.0, 2)
    restante = peso_por_lado
    pecas: list[str] = []
    for anilha in ANILHAS_COMERCIAIS:
        qtd = int((restante + 1e-6) // anilha)
        if qtd > 0:
            pecas.append(f"{qtd}x {anilha:g} kg")
            restante = round(restante - (qtd * anilha), 2)

    decomposicao = " + ".join(pecas) if pecas else "Nenhuma anilha padrao"
    linhas = [
        f"Carga total: {peso_total:g} kg (Barra padrao: 20 kg)",
        f"Peso por lado: {peso_por_lado:g} kg",
        f"Anilhas por lado: {decomposicao}",
    ]
    if restante > 0.01:
        linhas.append(
            f"Observacao: sobram {restante:g} kg por lado (menor anilha comercial considerada: 1.25 kg)."
        )

    return {
        "intencao": "calculadora_anilhas",
        "titulo": f"Montagem da Barra: {peso_total:g} kg",
        "resposta": "\n".join(linhas),
        "sugestoes": [f"1rm {peso_total:g} 8", "Volume semanal", "Estoque de suplementos"],
    }


def _responder_estoque_suplementos(
    panorama: list[dict[str, Any]],
    item_especifico: dict[str, Any] | None,
) -> dict[str, Any]:
    if not panorama:
        return {
            "intencao": "estoque_suplementos",
            "titulo": "Estoque de Suplementos",
            "resposta": "Nenhum suplemento ativo cadastrado no estoque no momento.",
            "sugestoes": ["Volume semanal", "Resumo da semana"],
        }

    if item_especifico is not None:
        termino = item_especifico["data_prevista_termino"] or "Sem previsao"
        linhas = [
            f"Suplemento: {item_especifico['nome']}",
            f"Status: {item_especifico['status_estoque']} ({item_especifico['percentual_restante']:.1f}% restante)",
            f"Saldo atual: {item_especifico['peso_restante_g']:g}g / {item_especifico['peso_total_g']:g}g ({item_especifico['doses_restantes']} doses)",
            f"Autonomia estimada: {item_especifico['dias_autonomia']} dias (termino previsto: {termino})",
        ]
        if item_especifico["status_estoque"] in {"Critico", "Atencao"}:
            loja = item_especifico["loja_nome"] or "sua loja favorita"
            linhas.append(
                f"Alerta de reposicao: providencie a compra em {loja} antes de {termino}."
            )
        return {
            "intencao": "estoque_suplementos",
            "titulo": f"Estoque: {item_especifico['nome']}",
            "resposta": "\n".join(linhas),
            "sugestoes": ["Estoque de suplementos", "Volume semanal", "Resumo da semana"],
        }

    linhas_gerais: list[str] = []
    urgentes = 0
    for item in panorama:
        termino = item["data_prevista_termino"] or "esgotado"
        if item["status_estoque"] in {"Critico", "Atencao"}:
            urgentes += 1
        linhas_gerais.append(
            f"- {item['nome']} [{item['status_estoque']}]: {item['doses_restantes']} doses "
            f"({item['percentual_restante']:.0f}%) | {item['dias_autonomia']} dias (ate {termino})"
        )

    if urgentes > 0:
        linhas_gerais.append(
            f"\nAlerta: {urgentes} item(ns) exigem atencao ou reposicao em breve."
        )
    else:
        linhas_gerais.append("\nTodos os suplementos estao em nivel estavel.")

    return {
        "intencao": "estoque_suplementos",
        "titulo": "Panorama de Suplementacao",
        "resposta": "\n".join(linhas_gerais),
        "sugestoes": [str(panorama[0]["nome"]), "Volume semanal", "Resumo da semana"],
    }


def _responder_volume_semanal() -> dict[str, Any]:
    volumes = obter_volume_semanal_por_musculo(dias=7)
    if not volumes:
        return {
            "intencao": "volume_semanal",
            "titulo": "Volume Semanal (7 dias)",
            "resposta": (
                "Nenhuma serie valida (W ou F) foi registrada nos ultimos 7 dias. "
                "Conclua uma sessao de musculacao para avaliar o volume por grupo muscular."
            ),
            "sugestoes": ["Resumo da semana", "Recorde Supino Reto", "Estoque de suplementos"],
        }

    ideais = [v["grupo_muscular"] for v in volumes if v["faixa_status"] == "Ideal"]
    baixos = [v["grupo_muscular"] for v in volumes if v["faixa_status"] == "Baixo"]
    altos = [v["grupo_muscular"] for v in volumes if v["faixa_status"] == "Alto"]

    linhas = ["Series validas nos ultimos 7 dias (meta hipertrofia: 10 a 20 series):"]
    for v in volumes:
        linhas.append(
            f"- {v['grupo_muscular']}: {v['series_validas']} series ({v['volume_kg']:.0f} kg) -> {v['faixa_status']}"
        )

    resumo_faixas: list[str] = []
    if ideais:
        resumo_faixas.append("Na faixa ideal: " + ", ".join(ideais))
    if baixos:
        resumo_faixas.append("Volume baixo (<10): " + ", ".join(baixos))
    if altos:
        resumo_faixas.append("Volume alto (>20): " + ", ".join(altos))
    if resumo_faixas:
        linhas.append("")
        linhas.extend(resumo_faixas)

    return {
        "intencao": "volume_semanal",
        "titulo": "Balanco de Volume Semanal",
        "resposta": "\n".join(linhas),
        "sugestoes": ["Resumo da semana", "Recorde Supino Reto", "Estoque de suplementos"],
    }


def _responder_resumo_treino() -> dict[str, Any]:
    data_corte = datetime.now() - timedelta(days=7)
    with get_db_session() as session:
        ultima_sessao = session.scalar(
            select(SessaoTreino)
            .where(SessaoTreino.data_fim.is_not(None))
            .options(
                selectinload(SessaoTreino.ficha),
                selectinload(SessaoTreino.series),
            )
            .order_by(desc(SessaoTreino.data_fim), desc(SessaoTreino.id))
            .limit(1)
        )

        sessoes_7d = list(
            session.scalars(
                select(SessaoTreino)
                .where(
                    SessaoTreino.data_fim.is_not(None),
                    SessaoTreino.data_inicio >= data_corte,
                )
                .options(selectinload(SessaoTreino.series))
            ).all()
        )

        cardios_7d = list(
            session.scalars(
                select(SessaoCardio).where(SessaoCardio.data >= data_corte)
            ).all()
        )

        linhas: list[str] = []
        if ultima_sessao is not None:
            nome_ficha = (
                ultima_sessao.ficha.nome
                if ultima_sessao.ficha is not None
                else "Treino Livre"
            )
            data_ref = ultima_sessao.data_fim or ultima_sessao.data_inicio
            series_val = [
                sr for sr in ultima_sessao.series if sr.tipo_serie in {"W", "F"}
            ]
            tonelagem_ult = sum(
                float(sr.carga_kg) * int(sr.repeticoes) for sr in series_val
            )
            linhas.append(
                f"Ultimo treino: {nome_ficha} em {data_ref.strftime('%d/%m/%Y')} "
                f"({len(series_val)} series validas | {tonelagem_ult:.0f} kg movimentados)"
            )
        else:
            linhas.append("Ultimo treino: nenhuma sessao muscular concluida ainda.")

        tonelagem_7d = sum(
            float(sr.carga_kg) * int(sr.repeticoes)
            for s in sessoes_7d
            for sr in s.series
            if sr.tipo_serie in {"W", "F"}
        )
        km_7d = round(sum(float(c.distancia_km) for c in cardios_7d), 2)
        kcal_cardio_7d = sum(int(c.calorias_estimadas) for c in cardios_7d)

        linhas.append(
            f"Ultimos 7 dias (Musculacao): {len(sessoes_7d)} treino(s) | {tonelagem_7d:.0f} kg de volume total"
        )
        linhas.append(
            f"Ultimos 7 dias (Cardio): {len(cardios_7d)} sessao(oes) | {km_7d:g} km ({kcal_cardio_7d} kcal)"
        )

    bio = obter_historico_biometria()
    if bio["historico"]:
        sinal = "+" if bio["variacao_peso_kg"] > 0 else ""
        linhas.append(
            f"Peso corporal atual: {bio['peso_atual_kg']:.1f} kg (variacao acumulada: {sinal}{bio['variacao_peso_kg']:.1f} kg)"
        )

    return {
        "intencao": "resumo_treino",
        "titulo": "Resumo de Treinos e Semana",
        "resposta": "\n".join(linhas),
        "sugestoes": ["Volume semanal", "Estoque de suplementos", "Recorde Supino Reto"],
    }


def _responder_progressao_exercicio(exercicio_id: int) -> dict[str, Any]:
    prog = sugerir_progressao_exercicio(exercicio_id)
    with get_db_session() as session:
        exercicio = session.get(Exercicio, exercicio_id)
        nota_fixa = exercicio.nota_fixa if exercicio is not None else None

        series_hist = list(
            session.scalars(
                select(SerieExecutada)
                .join(SessaoTreino, SerieExecutada.sessao_id == SessaoTreino.id)
                .where(
                    SessaoTreino.data_fim.is_not(None),
                    SerieExecutada.exercicio_id == exercicio_id,
                    SerieExecutada.tipo_serie.in_(["W", "F"]),
                    SerieExecutada.carga_kg > 0.0,
                    SerieExecutada.repeticoes > 0,
                )
            ).all()
        )

    if not series_hist:
        linhas = [
            f"Exercicio: {prog['exercicio_nome']}",
            prog["resumo_curto"],
        ]
        if nota_fixa:
            linhas.append(f"Nota fixa: {nota_fixa}")
        return {
            "intencao": "progressao_exercicio",
            "titulo": f"Analise: {prog['exercicio_nome']}",
            "resposta": "\n".join(linhas),
            "sugestoes": ["Volume semanal", "1rm 80 10", "Resumo da semana"],
        }

    pr_carga = round(max(float(s.carga_kg) for s in series_hist), 1)
    melhor_1rm = max(
        calcular_epley_1rm(float(s.carga_kg), int(s.repeticoes))
        for s in series_hist
    )
    sessoes_unicas = len({s.sessao_id for s in series_hist})

    linhas = [
        f"Exercicio: {prog['exercicio_nome']} ({sessoes_unicas} sessao(oes) registradas)",
        f"Recorde de Carga (PR): {pr_carga:g} kg | Melhor 1RM Estimado: {melhor_1rm:.1f} kg",
        f"Ultima sessao: {prog['carga_ultima']:g} kg (~{prog['reps_referencia']} reps | RIR medio {prog['rir_medio']})",
        f"Recomendacao [{prog['status']}]: {prog['resumo_curto']}",
    ]
    if nota_fixa:
        linhas.append(f"Nota fixa salva: {nota_fixa}")

    return {
        "intencao": "progressao_exercicio",
        "titulo": f"Progressao: {prog['exercicio_nome']}",
        "resposta": "\n".join(linhas),
        "sugestoes": [
            f"Anilhas {int(round(prog['carga_sugerida']))}kg"
            if prog["carga_sugerida"] >= 20
            else "Volume semanal",
            f"1rm {prog['carga_ultima']:g} {max(1, prog['reps_referencia'])}",
            "Volume semanal",
        ],
    }


def _responder_ofensiva() -> dict[str, Any]:
    dados = calcular_ofensiva()
    ofensiva_dias = int(dados["ofensiva_dias"])
    maior_ofensiva = int(dados["maior_ofensiva_dias"])
    titulo_atual = str(dados["titulo_atual"])
    proximo_titulo = dados["proximo_titulo"]
    dias_para_proximo = int(dados["dias_para_proximo"])
    treinos_semana = int(dados["treinos_semana_atual"])
    meta_semanal = int(dados["meta_semanal"])
    faltam_semana = int(dados["faltam_semana_atual"])

    linhas = [
        f"Ofensiva atual: {ofensiva_dias} dia(s) de treino acumulados (Titulo: {titulo_atual}).",
        f"Maior ofensiva historica: {maior_ofensiva} dia(s).",
    ]
    if dados["meta_semana_cumprida"]:
        linhas.append(
            f"Semana atual protegida: {treinos_semana}/{meta_semanal} dias concluidos."
        )
    else:
        linhas.append(
            f"Semana atual: {treinos_semana}/{meta_semanal} dias. "
            f"Falta(m) {faltam_semana} dia(s) nesta semana para proteger a sequencia."
        )

    if proximo_titulo is not None:
        linhas.append(
            f"Proximo titulo: {proximo_titulo} (faltam {dias_para_proximo} dia(s) de treino)."
        )
    else:
        linhas.append("Nivel maximo atingido: Lenda P4.")

    return {
        "intencao": "ofensiva",
        "titulo": f"Ofensiva - {titulo_atual}",
        "resposta": "\n".join(linhas),
        "sugestoes": [
            "Volume semanal",
            "Resumo da semana",
            "Estoque de suplementos",
        ],
    }


def _responder_ajuda() -> dict[str, Any]:
    linhas = [
        "Sou o P4 Coach Offline. Posso analisar seus dados locais instantaneamente:",
        "- Estoque de suplementos: autonomia, doses restantes e previsao de compra.",
        "- Progressao e recordes: PR de carga, 1RM e meta para o proximo treino.",
        "- Volume semanal: series validas por grupo muscular nos ultimos 7 dias.",
        "- Resumo da semana: balanco de musculacao, cardio e peso corporal.",
        "- Calculadoras de bolso: '1rm 80 10' ou 'anilhas 80kg'.",
    ]
    return {
        "intencao": "ajuda",
        "titulo": "Central P4 Coach Offline",
        "resposta": "\n".join(linhas),
        "sugestoes": list(SUGESTOES_PADRAO),
    }


def responder_coach_local(mensagem: str) -> dict[str, Any]:
    """Roteador deterministico offline do P4 Coach com tolerancia a erros de digitacao."""
    texto_norm = _normalizar_texto(mensagem)
    if not texto_norm or texto_norm in {
        "ajuda",
        "help",
        "comandos",
        "oi",
        "ola",
        "menu",
        "o que voce faz",
    }:
        return _responder_ajuda()

    # 1. Calculadora de 1RM (ex: '1rm 80 10' ou '1rm 80kg 10 reps')
    if re.search(r"\b1\s*rm\b", texto_norm) or texto_norm.startswith("epley"):
        resp_1rm = _responder_calculadora_1rm(texto_norm)
        if resp_1rm is not None:
            return resp_1rm

    # Carrega catalogos leves para correspondencia fuzzy
    panorama_estoque = obter_panorama_estoque_suplementos()
    with get_db_session() as session:
        exercicios_db = list(
            session.scalars(select(Exercicio).order_by(Exercicio.nome.asc())).all()
        )
    catalogo_exercicios = [(ex.id, ex.nome) for ex in exercicios_db]
    catalogo_suplementos = [(item, str(item["nome"])) for item in panorama_estoque]

    # 2. Calculadora de Anilhas (ex: 'anilhas 70' ou 'barra 80kg')
    tem_palavra_anilha = any(
        p in texto_norm for p in ("anilha", "anilhas", "montar barra")
    )
    tem_padrao_barra_peso = bool(
        re.search(r"^(?:calcular\s+)?barra\s+\d", texto_norm)
    )
    if tem_palavra_anilha or tem_padrao_barra_peso:
        return _responder_calculadora_anilhas(texto_norm)

    # 2B. Ofensiva / Sequencia / Titulo de Honra
    gatilhos_ofensiva = (
        "ofensiva",
        "sequencia",
        "streak",
        "meu titulo",
        "titulo de honra",
        "meta semanal",
    )
    if any(g in texto_norm for g in gatilhos_ofensiva):
        return _responder_ofensiva()

    # 3. Volume Semanal por Grupo Muscular
    gatilhos_volume = (
        "volume semanal",
        "volume por musculo",
        "volume muscular",
        "series na semana",
        "divisao semanal",
        "grupos musculares",
    )
    if any(g in texto_norm for g in gatilhos_volume) or (
        "volume" in texto_norm
        and any(
            p in texto_norm
            for p in ("semana", "semanal", "musculo", "7 dias", "ideal", "baixo", "alto")
        )
    ):
        return _responder_volume_semanal()

    # 4. Resumo do Ultimo Treino / Semana
    gatilhos_resumo = (
        "ultimo treino",
        "resumo da semana",
        "resumo semanal",
        "balanco",
        "minha semana",
        "treinos da semana",
        "como foi a semana",
        "cardio da semana",
        "variacao de peso",
        "meu peso",
    )
    if any(g in texto_norm for g in gatilhos_resumo):
        return _responder_resumo_treino()

    # 5. Estoque de Suplementos
    palavras_estoque = (
        "estoque",
        "suplemento",
        "suplementos",
        "autonomia",
        "pote",
        "repor",
        "reposicao",
        "acabar",
        "acabando",
    )
    tem_gatilho_progressao = any(
        p in texto_norm
        for p in ("recorde", "progressao", "quanto pegar", "quanto colocar", "subir carga", "pr ")
    )
    sup_match = (
        None
        if tem_gatilho_progressao
        else _buscar_melhor_correspondencia(texto_norm, catalogo_suplementos)
    )
    if any(p in texto_norm for p in palavras_estoque) or sup_match is not None:
        return _responder_estoque_suplementos(panorama_estoque, sup_match)

    # 6. Recorde / Progressao de Exercicio
    ex_id_match = _buscar_melhor_correspondencia(texto_norm, catalogo_exercicios)
    if ex_id_match is not None:
        return _responder_progressao_exercicio(int(ex_id_match))

    palavras_progressao = (
        "recorde",
        "progressao",
        "quanto pegar",
        "quanto colocar",
        "subir carga",
        "proxima carga",
        "pr ",
    )
    if any(p in texto_norm for p in palavras_progressao) or texto_norm == "pr":
        exemplos = [f"Recorde {ex.nome}" for ex in exercicios_db[:3]]
        return {
            "intencao": "progressao_exercicio",
            "titulo": "Qual exercicio deseja consultar?",
            "resposta": (
                "Nao identifiquei o nome do exercicio na pergunta. "
                "Digite o nome do exercicio (ex: 'recorde supino reto' ou 'quanto pegar no leg press')."
            ),
            "sugestoes": exemplos or list(SUGESTOES_PADRAO[:3]),
        }

    # 7. Fallback Inteligente
    return _responder_ajuda()
