from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base, get_db_session


class AppConfig(Base):
    __tablename__ = "app_config"

    chave: Mapped[str] = mapped_column(String(80), primary_key=True)
    valor: Mapped[str] = mapped_column(String(255), nullable=False)

    def __repr__(self) -> str:
        return f"<AppConfig(chave='{self.chave}', valor='{self.valor}')>"


def get_config(chave: str, default: str = "") -> str:
    """Busca o valor persistido de uma chave de configuracao no SQLite."""
    with get_db_session() as session:
        registro = session.get(AppConfig, chave)
        if registro is None:
            return default
        return registro.valor


def set_config(chave: str, valor: str) -> None:
    """Cria ou atualiza uma chave de configuracao no SQLite."""
    with get_db_session() as session:
        registro = session.get(AppConfig, chave)
        if registro is None:
            session.add(AppConfig(chave=chave, valor=str(valor)))
        else:
            registro.valor = str(valor)
        session.flush()
