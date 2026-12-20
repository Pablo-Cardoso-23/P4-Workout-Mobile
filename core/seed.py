from sqlalchemy import func, select, text

from core.database import Base, engine, get_db_session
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
from models.workout_models import Exercicio, Ficha, FichaExercicio, SerieExecutada

CATALOGO_INICIAL: list[dict[str, str]] = [
    # Peito
    {"nome": "Supino Reto com Barra", "grupo_muscular": "Peito", "equipamento": "Barra"},
    {"nome": "Supino Inclinado com Halteres", "grupo_muscular": "Peito", "equipamento": "Halter"},
    {"nome": "Crucifixo na Polia (Crossover)", "grupo_muscular": "Peito", "equipamento": "Polia"},
    # Costas
    {"nome": "Puxada Alta Frontal", "grupo_muscular": "Costas", "equipamento": "Polia"},
    {"nome": "Remada Curvada Pronada", "grupo_muscular": "Costas", "equipamento": "Barra"},
    {"nome": "Remada Baixa no Triângulo", "grupo_muscular": "Costas", "equipamento": "Polia"},
    # Ombros
    {"nome": "Desenvolvimento com Halteres", "grupo_muscular": "Ombros", "equipamento": "Halter"},
    {"nome": "Elevação Lateral com Halteres", "grupo_muscular": "Ombros", "equipamento": "Halter"},
    {"nome": "Crucifixo Inverso na Máquina", "grupo_muscular": "Ombros", "equipamento": "Máquina"},
    # Bíceps
    {"nome": "Rosca Direta com Barra W", "grupo_muscular": "Bíceps", "equipamento": "Barra"},
    {"nome": "Rosca Scott na Máquina", "grupo_muscular": "Bíceps", "equipamento": "Máquina"},
    # Tríceps
    {"nome": "Tríceps Pulley na Corda", "grupo_muscular": "Tríceps", "equipamento": "Polia"},
    {"nome": "Tríceps Francês com Halter", "grupo_muscular": "Tríceps", "equipamento": "Halter"},
    # Pernas
    {"nome": "Agachamento Livre com Barra", "grupo_muscular": "Pernas", "equipamento": "Barra"},
    {"nome": "Leg Press 45°", "grupo_muscular": "Pernas", "equipamento": "Máquina"},
    {"nome": "Stiff com Barra", "grupo_muscular": "Pernas", "equipamento": "Barra"},
    {"nome": "Cadeira Extensora", "grupo_muscular": "Pernas", "equipamento": "Máquina"},
    {"nome": "Mesa Flexora", "grupo_muscular": "Pernas", "equipamento": "Máquina"},
    # Core
    {"nome": "Abdominal Infra Paralelas", "grupo_muscular": "Core", "equipamento": "Peso Corporal"},
    {"nome": "Abdominal Crunch na Polia", "grupo_muscular": "Core", "equipamento": "Polia"},
]


def init_db() -> None:
    """Cria as tabelas do banco SQLite, aplica migracoes idempotentes e popula apenas o catalogo neutro de exercicios."""
    _ = (
        Ficha,
        MetaNutricional,
        ItemChecklistNutri,
        RegistroDiarioNutri,
        CheckItemDiario,
        RegistroBiometria,
        LojaSuplemento,
        SuplementoEstoque,
        SessaoCardio,
        AppConfig,
    )
    Base.metadata.create_all(bind=engine)

    with get_db_session() as session:
        colunas_atuais = {
            str(row[1])
            for row in session.execute(
                text("PRAGMA table_info(sessoes_treino)")
            ).all()
        }
        novas_colunas = [
            ("duracao_segundos", "INTEGER"),
            ("fc_media", "INTEGER"),
            ("calorias_estimadas", "INTEGER"),
            ("percepcao_esforco", "INTEGER"),
        ]
        for col_nome, col_tipo in novas_colunas:
            if col_nome not in colunas_atuais:
                session.execute(
                    text(
                        f"ALTER TABLE sessoes_treino ADD COLUMN {col_nome} {col_tipo}"
                    )
                )

        colunas_estoque = {
            str(row[1])
            for row in session.execute(
                text("PRAGMA table_info(suplementos_estoque)")
            ).all()
        }
        if "loja_id" not in colunas_estoque:
            session.execute(
                text(
                    "ALTER TABLE suplementos_estoque ADD COLUMN loja_id INTEGER "
                    "REFERENCES lojas_suplementos(id) ON DELETE SET NULL"
                )
            )
        novas_colunas_estoque = [
            ("peso_total_g", "FLOAT NOT NULL DEFAULT 300.0"),
            ("peso_restante_g", "FLOAT NOT NULL DEFAULT 300.0"),
            ("dose_padrao_g", "FLOAT NOT NULL DEFAULT 5.0"),
        ]
        for col_n, col_def in novas_colunas_estoque:
            if col_n not in colunas_estoque:
                session.execute(
                    text(
                        f"ALTER TABLE suplementos_estoque ADD COLUMN {col_n} {col_def}"
                    )
                )

        colunas_checklist = {
            str(row[1])
            for row in session.execute(
                text("PRAGMA table_info(itens_checklist_nutri)")
            ).all()
        }
        novas_colunas_checklist = [
            ("quantidade_gramas", "FLOAT NOT NULL DEFAULT 100.0"),
            ("tipo_macro", "VARCHAR(30) NOT NULL DEFAULT 'Proteína'"),
            ("proteina_g", "FLOAT NOT NULL DEFAULT 0.0"),
            ("carboidrato_g", "FLOAT NOT NULL DEFAULT 0.0"),
        ]
        for col_n, col_def in novas_colunas_checklist:
            if col_n not in colunas_checklist:
                session.execute(
                    text(
                        f"ALTER TABLE itens_checklist_nutri ADD COLUMN {col_n} {col_def}"
                    )
                )

        colunas_ficha_ex = {
            str(row[1])
            for row in session.execute(
                text("PRAGMA table_info(ficha_exercicios)")
            ).all()
        }
        if "observacoes" not in colunas_ficha_ex:
            session.execute(
                text(
                    "ALTER TABLE ficha_exercicios ADD COLUMN observacoes VARCHAR(255)"
                )
            )

        colunas_exercicios = {
            str(row[1])
            for row in session.execute(
                text("PRAGMA table_info(exercicios)")
            ).all()
        }
        if "nota_fixa" not in colunas_exercicios:
            session.execute(
                text("ALTER TABLE exercicios ADD COLUMN nota_fixa TEXT")
            )

        # Limpeza segura de eventual erro de digitacao legado 'Desenvolvimento com Haleres'
        ex_errado = session.scalar(
            select(Exercicio).where(Exercicio.nome == "Desenvolvimento com Haleres")
        )
        if ex_errado is not None:
            ex_correto = session.scalar(
                select(Exercicio).where(
                    Exercicio.nome == "Desenvolvimento com Halteres"
                )
            )
            if ex_correto is not None and ex_correto.id != ex_errado.id:
                for fe in session.scalars(
                    select(FichaExercicio).where(
                        FichaExercicio.exercicio_id == ex_errado.id
                    )
                ).all():
                    fe.exercicio_id = ex_correto.id
                for se in session.scalars(
                    select(SerieExecutada).where(
                        SerieExecutada.exercicio_id == ex_errado.id
                    )
                ).all():
                    se.exercicio_id = ex_correto.id
                session.flush()
                session.delete(ex_errado)
            else:
                ex_errado.nome = "Desenvolvimento com Halteres"

        if session.get(AppConfig, "theme_mode") is None:
            session.add(AppConfig(chave="theme_mode", valor="system"))
        if session.get(AppConfig, "streak_meta_semanal") is None:
            session.add(AppConfig(chave="streak_meta_semanal", valor="5"))
        session.flush()

        total_exercicios = session.scalar(select(func.count(Exercicio.id))) or 0
        if total_exercicios == 0:
            for item in CATALOGO_INICIAL:
                session.add(
                    Exercicio(
                        nome=item["nome"],
                        grupo_muscular=item["grupo_muscular"],
                        equipamento=item["equipamento"],
                    )
                )
            session.flush()
