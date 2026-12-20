from typing import Any

import flet as ft

from core.theme import build_card_shadow, build_input_border, get_palette
from services.coach_service import responder_coach_local

_SUGESTOES_INICIAIS: list[str] = [
    "Estoque de suplementos",
    "Volume semanal",
    "Ultimo treino",
    "1RM 80 10",
    "Anilhas 70",
]

_MENSAGEM_BOAS_VINDAS: dict[str, str] = {
    "autor": "coach",
    "titulo": "P4 Coach Offline",
    "texto": (
        "Sou seu assistente local 100% offline. "
        "Consulto seus recordes pessoais, volume semanal por musculo, "
        "autonomia do estoque de suplementos, sugestoes de progressao "
        "e calculadoras de 1RM e anilhas. "
        "Toque em um atalho abaixo ou digite sua pergunta."
    ),
}

_HISTORICO_SESSAO: list[dict[str, str]] = [dict(_MENSAGEM_BOAS_VINDAS)]
_SUGESTOES_ATUAIS: list[str] = list(_SUGESTOES_INICIAIS)


def resetar_historico_coach() -> None:
    _HISTORICO_SESSAO.clear()
    _HISTORICO_SESSAO.append(dict(_MENSAGEM_BOAS_VINDAS))
    _SUGESTOES_ATUAIS.clear()
    _SUGESTOES_ATUAIS.extend(_SUGESTOES_INICIAIS)


def abrir_p4_coach(page: ft.Page) -> ft.BottomSheet:
    pal = get_palette(page)

    lista_mensagens = ft.ListView(
        height=340,
        spacing=10,
        auto_scroll=True,
        padding=ft.Padding.symmetric(vertical=4),
    )

    barra_chips = ft.Row(
        scroll=ft.ScrollMode.HIDDEN,
        spacing=8,
    )

    def _criar_bolha(item: dict[str, str]) -> ft.Control:
        if item["autor"] == "usuario":
            return ft.Container(
                padding=ft.Padding.only(left=44),
                alignment=ft.Alignment.CENTER_RIGHT,
                content=ft.Container(
                    bgcolor=pal.primary,
                    border_radius=14,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    shadow=build_card_shadow(pal),
                    content=ft.Text(
                        item["texto"],
                        color=pal.on_primary,
                        size=13,
                    ),
                ),
            )

        return ft.Container(
            padding=ft.Padding.only(right=24),
            alignment=ft.Alignment.CENTER_LEFT,
            content=ft.Container(
                bgcolor=pal.surface,
                border=ft.Border.all(1, pal.border),
                border_radius=14,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                shadow=build_card_shadow(pal),
                content=ft.Column(
                    spacing=4,
                    tight=True,
                    controls=[
                        ft.Text(
                            item.get("titulo", "P4 Coach"),
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=pal.primary,
                        ),
                        ft.Text(
                            item["texto"],
                            size=13,
                            color=pal.text,
                            selectable=True,
                        ),
                    ],
                ),
            ),
        )

    def _renderizar_mensagens() -> None:
        lista_mensagens.controls = [_criar_bolha(item) for item in _HISTORICO_SESSAO]

    def _enviar_mensagem(texto_bruto: str) -> None:
        mensagem = (texto_bruto or "").strip()
        if not mensagem:
            return

        _HISTORICO_SESSAO.append(
            {
                "autor": "usuario",
                "titulo": "Voce",
                "texto": mensagem,
            }
        )

        resultado = responder_coach_local(mensagem)
        _HISTORICO_SESSAO.append(
            {
                "autor": "coach",
                "titulo": str(resultado.get("titulo") or "P4 Coach"),
                "texto": str(resultado.get("resposta") or ""),
            }
        )

        novas_sugestoes = resultado.get("sugestoes") or []
        if novas_sugestoes:
            _SUGESTOES_ATUAIS.clear()
            _SUGESTOES_ATUAIS.extend(str(s) for s in novas_sugestoes if str(s).strip())

        campo_pergunta.value = ""
        _renderizar_mensagens()
        _renderizar_chips()
        page.update()

    def _criar_chip(texto_chip: str) -> ft.Control:
        def _ao_tocar(_: Any = None, prompt: str = texto_chip) -> None:
            _enviar_mensagem(prompt)

        return ft.Container(
            bgcolor=pal.primary_surface,
            border=ft.Border.all(1, pal.primary_border),
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            ink=True,
            on_click=_ao_tocar,
            content=ft.Text(
                texto_chip,
                size=12,
                weight=ft.FontWeight.W_600,
                color=pal.primary,
            ),
        )

    def _renderizar_chips() -> None:
        sugestoes = _SUGESTOES_ATUAIS or _SUGESTOES_INICIAIS
        barra_chips.controls = [_criar_chip(s) for s in sugestoes]

    def _ao_enviar_campo(_: Any = None) -> None:
        _enviar_mensagem(campo_pergunta.value or "")

    def _limpar_conversa(_: Any = None) -> None:
        resetar_historico_coach()
        campo_pergunta.value = ""
        _renderizar_mensagens()
        _renderizar_chips()
        page.update()

    def _fechar_sheet(_: Any = None) -> None:
        try:
            page.pop_dialog()
        except Exception:
            pass

    campo_pergunta = ft.TextField(
        hint_text="Ex: recorde supino, creatina, anilhas 70...",
        expand=True,
        dense=True,
        text_size=13,
        color=pal.text,
        bgcolor=pal.surface,
        border=build_input_border(pal, radius=12.0),
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        on_submit=_ao_enviar_campo,
    )

    btn_enviar = ft.IconButton(
        icon=ft.Icons.SEND_ROUNDED,
        icon_size=20,
        bgcolor=pal.primary,
        icon_color=pal.on_primary,
        tooltip="Enviar mensagem",
        on_click=_ao_enviar_campo,
    )

    cabecalho = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Row(
                spacing=10,
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=36,
                        height=36,
                        border_radius=10,
                        bgcolor=pal.primary_surface,
                        border=ft.Border.all(1, pal.primary_border),
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(
                            ft.Icons.AUTO_AWESOME_OUTLINED,
                            size=20,
                            color=pal.primary,
                        ),
                    ),
                    ft.Column(
                        spacing=1,
                        expand=True,
                        controls=[
                            ft.Text(
                                "P4 Coach",
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color=pal.text,
                            ),
                            ft.Text(
                                "Assistente Local Offline",
                                size=11,
                                color=pal.text_muted,
                            ),
                        ],
                    ),
                ],
            ),
            ft.Row(
                spacing=2,
                tight=True,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.DELETE_SWEEP_OUTLINED,
                        icon_size=20,
                        icon_color=pal.text_muted,
                        tooltip="Limpar conversa",
                        on_click=_limpar_conversa,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_size=20,
                        icon_color=pal.text_muted,
                        tooltip="Fechar",
                        on_click=_fechar_sheet,
                    ),
                ],
            ),
        ],
    )

    _renderizar_mensagens()
    _renderizar_chips()

    sheet = ft.BottomSheet(
        bgcolor=pal.card,
        scrollable=True,
        use_safe_area=True,
        maintain_bottom_view_insets_padding=True,
        shape=ft.RoundedRectangleBorder(
            radius=ft.BorderRadius.only(top_left=24, top_right=24)
        ),
        content=ft.Container(
            padding=ft.Padding.only(left=16, right=16, top=10, bottom=18),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=38,
                                height=4,
                                border_radius=2,
                                bgcolor=pal.border,
                            )
                        ],
                    ),
                    cabecalho,
                    ft.Divider(height=1, color=pal.border),
                    lista_mensagens,
                    barra_chips,
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            campo_pergunta,
                            btn_enviar,
                        ],
                    ),
                ],
            ),
        ),
    )

    page.show_dialog(sheet)
    return sheet
